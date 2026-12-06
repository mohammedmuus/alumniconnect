import 'dart:async';
import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/links.dart';
import '../../core/saved.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../feed/feed_widgets.dart';
import '../notifications/notifications_screen.dart';
import '../people/connect_button.dart';
import 'chat_info_screen.dart';
import 'chat_parts.dart';
import 'chat_prefs.dart';
import 'group_screens.dart';
import 'voice.dart';

typedef Msg = Map<String, dynamic>;

const _docTypes = ['pdf', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'txt', 'csv'];
const _maxBytes = 15 * 1024 * 1024;

/// One conversation, as on the portal: text, photos, documents and voice
/// notes, replies to a message and comments shared from posts. Older
/// messages load as you scroll up; new ones arrive every few seconds.
class ChatScreen extends StatefulWidget {
  const ChatScreen({super.key, required this.person, this.comment, this.around, this.group = false});

  /// The other member. Only the id is needed; the rest fills in on load.
  final Map<String, dynamic> person;

  /// A post comment to send with the first message, as a private reply.
  final Map<String, dynamic>? comment;

  /// A message to open at, from a search, instead of the newest.
  final int? around;

  /// True for a group chat, where person holds the group's id and name.
  final bool group;

  @override
  State<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends State<ChatScreen> with WidgetsBindingObserver {
  final _text = TextEditingController();
  final _scroll = ScrollController();
  final _focus = FocusNode();
  late Map<String, dynamic> _member = Map.of(widget.person);
  List<Msg>? _messages;
  bool _allowed = true;
  bool _more = false;
  bool _loadingOlder = false;
  String? _error;
  int _after = 0;
  Timer? _poll;
  int _wait = 4;
  String? _since;
  int _temp = 0;

  Msg? _replyTo;
  Map<String, dynamic>? _comment;
  Upload? _file;
  String _fileLabel = '';
  VoiceRecorder? _recorder;

  /// Messages written without a connection. They show a clock and go out,
  /// in order, as soon as the connection is back, even after a restart.
  final List<_Waiting> _outbox = [];
  bool _flushing = false;

  String _status = '';
  bool _typing = false;
  bool _pinned = false;
  bool _muted = false;
  DateTime _typedAt = DateTime(2000);
  int? _found;
  final _foundKey = GlobalKey();

  String get _id => '${widget.person['id']}';
  String get _scope => widget.group ? 'groups' : 'messages';
  String get _outboxKey => 'outbox_$_id';

  @override
  void initState() {
    super.initState();
    _comment = widget.comment;
    WidgetsBinding.instance.addObserver(this);
    _scroll.addListener(_nearTop);
    _text.addListener(() {
      setState(() {});
      _pingTyping();
    });
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _poll?.cancel();
    _recorder?.dispose();
    _text.dispose();
    _scroll.dispose();
    _focus.dispose();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _wait = 4;
      _schedule(now: true);
      _flush();
    } else {
      _poll?.cancel();
    }
  }

  // ─────────────────────────────────────────────────────────────
  // LOADING
  // ─────────────────────────────────────────────────────────────
  Future<void> _load() async {
    try {
      final around = _found ?? widget.around;
      final data = await SessionScope.read(context).api.get('/$_scope/$_id/', query: {if (around != null) 'around': '$around'});
      if (!mounted) return;
      final rows = [for (final m in (data['messages'] as List?) ?? const []) Map<String, dynamic>.from(m as Map)];
      final waiting = await _restoreOutbox();
      if (!mounted) return;
      setState(() {
        _presence(data);
        _pinned = data['pinned'] == true;
        _muted = data['muted'] == true;
        _found = around != null && rows.any((m) => m['id'] == around) ? around : null;
        _member = {...?((data['member'] as Map?)?.cast<String, dynamic>()), if (data['state'] != null) 'state': data['state']};
        _allowed = data['allowed'] == true;
        _more = data['has_more'] == true;
        _messages = [...rows, ...waiting];
        _after = rows.isEmpty ? 0 : (rows.last['id'] as int);
        _since = data['now'] as String?;
        _error = null;
      });
      _schedule();
      _flush();
      if (_found != null) _showFound();
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  /// Brings a search result into view, then lets its highlight fade.
  void _showFound() {
    var tries = 0;
    void step(_) {
      if (!mounted || !_scroll.hasClients) return;
      final at = _foundKey.currentContext;
      if (at != null) {
        Scrollable.ensureVisible(at, alignment: .5, duration: const Duration(milliseconds: 250));
        Timer(const Duration(milliseconds: 2600), () {
          if (mounted) setState(() => _found = null);
        });
        return;
      }
      if (++tries > 12) return;
      _scroll.jumpTo((_scroll.offset + 500).clamp(0, _scroll.position.maxScrollExtent));
      WidgetsBinding.instance.addPostFrameCallback(step);
    }

    WidgetsBinding.instance.addPostFrameCallback(step);
  }

  Future<void> _search() async {
    final id = await Navigator.of(context).push<int>(
      GlassRoute(
        builder: (_) => ChatSearchScreen(id: _id, name: '${_member['first_name'] ?? ''}', scope: _scope),
      ),
    );
    if (id == null || !mounted) return;
    setState(() {
      _found = id;
      _messages = null;
    });
    await _load();
  }

  /// Online, last seen and typing, from any reply that carries them.
  void _presence(Map data) {
    final p = (data['presence'] as Map?) ?? data;
    if (!p.containsKey('status')) return;
    _status = '${p['status'] ?? ''}';
    _typing = p['typing'] == true;
  }

  /// Lets the other side see "typing", at most once every four seconds.
  void _pingTyping() {
    if (_text.text.trim().isEmpty || _messages == null || !_allowed) return;
    final now = DateTime.now();
    if (now.difference(_typedAt).inSeconds < 4) return;
    _typedAt = now;
    SessionScope.read(context).api.post('/$_scope/$_id/typing/').catchError((_) => <String, dynamic>{});
  }

  void _nearTop() {
    if (_more && !_loadingOlder && _scroll.hasClients && _scroll.position.extentAfter < 400) _older();
  }

  Future<void> _older() async {
    final rows = _messages;
    if (rows == null || rows.isEmpty) return;
    setState(() => _loadingOlder = true);
    try {
      final data = await SessionScope.read(context).api.get('/$_scope/$_id/', query: {'before': '${rows.first['id']}'});
      if (!mounted) return;
      final older = [for (final m in (data['messages'] as List?) ?? const []) Map<String, dynamic>.from(m as Map)];
      setState(() {
        _messages = [...older, ...rows];
        _more = data['has_more'] == true;
      });
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    } finally {
      if (mounted) setState(() => _loadingOlder = false);
    }
  }

  void _schedule({bool now = false}) {
    _poll?.cancel();
    _poll = Timer(now ? Duration.zero : Duration(seconds: _wait), _check);
  }

  /// New messages from the other person, how far they have read, and any
  /// message that changed since the last check: reactions and deletions.
  Future<void> _check() async {
    if (!mounted || _messages == null) return;
    try {
      final data = await SessionScope.read(context).api.get('/$_scope/$_id/new/', query: {'after': '$_after', 'since': ?_since});
      if (!mounted) return;
      final fresh = [for (final m in (data['messages'] as List?) ?? const []) Map<String, dynamic>.from(m as Map)];
      final changed = [for (final m in (data['changed'] as List?) ?? const []) Map<String, dynamic>.from(m as Map)];
      final seen = (data['seen'] as int?) ?? 0;
      setState(() {
        _presence(data);
        _since = (data['now'] as String?) ?? _since;
        final known = {for (final m in _messages!) m['id']};
        _messages = [..._messages!, ...fresh.where((m) => !known.contains(m['id']))];
        for (final c in changed) {
          _put(c, keepRead: true);
        }
        if (fresh.isNotEmpty) _after = fresh.map((m) => m['id'] as int).reduce((a, b) => a > b ? a : b);
        for (final m in _messages!) {
          if (m['mine'] == true && (m['id'] as int) <= seen) m['read'] = true;
        }
      });
      _wait = _typing ? 3 : (fresh.isEmpty ? (_wait + 1).clamp(4, 10) : 4);
      _flush();
    } on ApiError {
      _wait = 12;
    }
    if (mounted) _schedule();
  }

  // ─────────────────────────────────────────────────────────────
  // SENDING
  // ─────────────────────────────────────────────────────────────
  /// The message shows at once, faded, and settles when the server has it.
  /// If it fails, it disappears and the words go back in the box.
  Future<void> _send({Upload? voice, int seconds = 0}) async {
    final body = _text.text.trim();
    final file = voice ?? _file;
    if (body.isEmpty && file == null && _comment == null) return;
    final reply = _replyTo, comment = _comment, label = _fileLabel;
    final fields = <String, dynamic>{
      'body': body,
      if (reply != null) 'reply_to': '${reply['id']}',
      if (comment != null) 'comment': '${comment['id']}',
      if (voice != null) 'voice': '1',
      if (voice != null) 'seconds': '$seconds',
    };
    final temp = <String, dynamic>{
      'id': --_temp,
      'mine': true,
      'pending': true,
      'kind': file != null && voice == null && label == 'Photo' ? 'image' : 'text',
      if (file != null && voice == null && label == 'Photo') 'file': {'url': '', 'local': file.path},
      'body': body.isNotEmpty
          ? body
          : (voice != null
                ? 'Voice note'
                : file != null
                ? (label == 'Photo' ? '' : label)
                : 'Shared a comment'),
      'created_at': DateTime.now().toIso8601String(),
      if (reply != null) 'reply_to': {'who': reply['mine'] == true ? 'You' : _member['first_name'], 'preview': _preview(reply)},
    };
    setState(() {
      _messages = [...?_messages, temp];
      if (voice == null) {
        _text.clear();
        _file = null;
        _fileLabel = '';
      }
      _replyTo = null;
      _comment = null;
    });
    if (_scroll.hasClients) _scroll.animateTo(0, duration: const Duration(milliseconds: 260), curve: Curves.easeOut);
    final item = _Waiting(temp, fields, file);
    if (_outbox.isNotEmpty) {
      // Keep the order: this one waits behind the ones already waiting.
      _outbox.add(item);
      _saveOutbox();
      _flush();
      return;
    }
    try {
      await _deliver(item);
    } on ApiError catch (e) {
      if (!mounted) return;
      if (e.offline) {
        _outbox.add(item);
        _saveOutbox();
        toast(context, 'No connection. It will send when you are back online.');
        return;
      }
      setState(() {
        _messages = [...?_messages]..removeWhere((m) => m['id'] == temp['id']);
        if (voice == null && _text.text.isEmpty) {
          _text.text = body;
          _file = file;
          _fileLabel = label;
        }
        _replyTo ??= reply;
        _comment ??= comment;
      });
      toast(context, e.message);
    }
  }

  /// Sends one message and puts the server's copy in place of the faded one.
  Future<void> _deliver(_Waiting item) async {
    final api = SessionScope.read(context).api;
    final file = item.file;
    final data = file == null ? await api.post('/$_scope/$_id/', body: item.fields) : await api.multipart('/$_scope/$_id/', item.fields, [file]);
    if (!mounted) return;
    final msg = Map<String, dynamic>.from((data['message'] as Map?) ?? const {});
    setState(() {
      final rows = [...?_messages];
      final at = rows.indexWhere((m) => m['id'] == item.temp['id']);
      if (at >= 0) {
        if (msg.isEmpty) {
          rows.removeAt(at);
        } else {
          rows[at] = msg;
        }
      }
      _messages = rows;
      if (msg['id'] is int && (msg['id'] as int) > _after) _after = msg['id'] as int;
    });
  }

  /// Sends what is waiting, oldest first, and stops at the first sign that
  /// the connection is still down.
  Future<void> _flush() async {
    if (_flushing || _outbox.isEmpty || !mounted) return;
    _flushing = true;
    try {
      while (_outbox.isNotEmpty && mounted) {
        final item = _outbox.first;
        try {
          await _deliver(item);
        } on ApiError catch (e) {
          if (e.offline) break;
          if (mounted) {
            setState(() => _messages = [...?_messages]..removeWhere((m) => m['id'] == item.temp['id']));
            toast(context, e.message);
          }
        }
        _outbox.remove(item);
        await _saveOutbox();
      }
    } finally {
      _flushing = false;
    }
  }

  Future<void> _saveOutbox() => Saved.write(_outboxKey, [
    for (final w in _outbox)
      if (w.file == null || w.file!.path.isNotEmpty)
        {
          'temp': w.temp,
          'fields': w.fields,
          if (w.file != null) 'file': [w.file!.field, w.file!.path],
        },
  ]);

  /// Messages still waiting from an earlier visit, shown with their clock.
  Future<List<Msg>> _restoreOutbox() async {
    if (_outbox.isNotEmpty) return [for (final w in _outbox) w.temp];
    final saved = await Saved.read(_outboxKey);
    if (saved is! List) return const [];
    for (final row in saved) {
      if (row is! Map) continue;
      final temp = Map<String, dynamic>.from(row['temp'] as Map? ?? const {});
      final fields = Map<String, dynamic>.from(row['fields'] as Map? ?? const {});
      final f = row['file'];
      final file = f is List && f.length == 2 && File('${f[1]}').existsSync() ? Upload('${f[0]}', '${f[1]}') : null;
      if (f != null && file == null) continue;
      if (temp['id'] is int && (temp['id'] as int) <= _temp) _temp = (temp['id'] as int) - 1;
      _outbox.add(_Waiting(temp, fields, file));
    }
    return [for (final w in _outbox) w.temp];
  }

  /// Puts a fresh copy of a message in place of the old one.
  void _put(Msg fresh, {bool keepRead = false}) {
    final rows = _messages;
    if (rows == null) return;
    final at = rows.indexWhere((m) => m['id'] == fresh['id']);
    if (at < 0) return;
    if (keepRead && rows[at]['read'] == true) fresh['read'] = true;
    rows[at] = fresh;
  }

  // ─────────────────────────────────────────────────────────────
  // REACTIONS, DELETING AND UNDO
  // ─────────────────────────────────────────────────────────────
  Future<void> _react(Msg m, String kind) async {
    if (m['pending'] == true || m['deleted'] == true) return;
    HapticFeedback.selectionClick();
    // Show the change straight away, then take the server's copy.
    setState(() => m['reactions'] = toggleReaction(m['reactions'], kind));
    try {
      final data = await SessionScope.read(context).api.post('/messages/m/${m['id']}/react/', body: {'kind': kind});
      if (!mounted) return;
      final fresh = Map<String, dynamic>.from((data['message'] as Map?) ?? const {});
      if (fresh.isNotEmpty) setState(() => _put(fresh, keepRead: true));
    } on ApiError catch (e) {
      if (mounted) {
        toast(context, e.message);
        _check();
      }
    }
  }

  Future<void> _delete(Msg m, {required bool everyone}) async {
    final id = m['id'] as int;
    try {
      final data = await SessionScope.read(context).api.post('/messages/m/$id/delete/', body: {'everyone': everyone});
      if (!mounted) return;
      setState(() {
        if (data['removed'] == true) {
          _messages = [...?_messages]..removeWhere((r) => r['id'] == id);
        } else {
          final fresh = Map<String, dynamic>.from((data['message'] as Map?) ?? const {});
          if (fresh.isNotEmpty) _put(fresh);
        }
      });
      HapticFeedback.lightImpact();
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(
          SnackBar(
            content: Text('${data['note'] ?? 'Message deleted.'}'),
            duration: const Duration(seconds: 6),
            action: SnackBarAction(label: 'Undo', textColor: Brand.gold, onPressed: () => _undo(id)),
          ),
        );
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _undo(int id) async {
    try {
      final data = await SessionScope.read(context).api.post('/messages/m/$id/undo/');
      if (!mounted) return;
      final fresh = Map<String, dynamic>.from((data['message'] as Map?) ?? const {});
      if (fresh.isEmpty) return;
      setState(() {
        final rows = [...?_messages];
        final at = rows.indexWhere((r) => r['id'] == id);
        if (at >= 0) {
          rows[at] = fresh;
        } else {
          final next = rows.indexWhere((r) => (r['id'] as int) > id);
          rows.insert(next < 0 ? rows.length : next, fresh);
        }
        _messages = rows;
      });
      toast(context, 'Message restored.');
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  void _openInfo() {
    Navigator.of(context).push(
      GlassRoute(
        builder: (_) => widget.group ? GroupInfoScreen(id: _id, name: '${_member['name'] ?? ''}') : ChatInfoScreen(person: _member, id: _id),
      ),
    );
  }

  Future<void> _attach() async {
    final pick = await showModalBottomSheet<String>(
      context: context,
      backgroundColor: Colors.transparent,
      builder: (context) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Glass(
            tint: .86,
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                ListTile(
                  leading: const Icon(Icons.photo_outlined, color: Brand.maroon),
                  title: const Text('Photo from gallery'),
                  onTap: () => Navigator.pop(context, 'gallery'),
                ),
                ListTile(
                  leading: const Icon(Icons.photo_camera_outlined, color: Brand.maroon),
                  title: const Text('Take a photo'),
                  onTap: () => Navigator.pop(context, 'camera'),
                ),
                ListTile(
                  leading: const Icon(Icons.description_outlined, color: Brand.maroon),
                  title: const Text('Document'),
                  subtitle: const Text('PDF, Word, Excel, PowerPoint or text, up to 15 MB'),
                  onTap: () => Navigator.pop(context, 'document'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
    if (pick == null || !mounted) return;
    try {
      if (pick == 'document') {
        final f = await FilePicker.pickFile(type: FileType.custom, allowedExtensions: _docTypes);
        if (f == null || !mounted) return;
        final bytes = await f.readAsBytes();
        if (!mounted) return;
        if (bytes.length > _maxBytes) {
          toast(context, 'Choose a file smaller than 15 MB.');
          return;
        }
        setState(() {
          _file = Upload.bytes('file', bytes, f.name);
          _fileLabel = f.name;
        });
      } else {
        final x = await ImagePicker().pickImage(
          source: pick == 'camera' ? ImageSource.camera : ImageSource.gallery,
          maxWidth: 2560,
          maxHeight: 2560,
          imageQuality: 92,
        );
        if (x == null || !mounted) return;
        setState(() {
          _file = Upload('file', x.path);
          _fileLabel = 'Photo';
        });
      }
    } on PlatformException {
      if (mounted) toast(context, 'The file could not be opened. Please allow access and try again.');
    }
  }

  Future<void> _startVoice() async {
    final rec = VoiceRecorder();
    bool started;
    try {
      started = await rec.start();
    } on PlatformException {
      started = false;
    }
    if (!mounted) {
      await rec.dispose();
      return;
    }
    if (!started) {
      await rec.dispose();
      if (mounted) toast(context, 'Allow the microphone for Alumni Connect to record a voice note.');
      return;
    }
    HapticFeedback.mediumImpact();
    setState(() => _recorder = rec);
  }

  Future<void> _stopVoice({required bool send}) async {
    final rec = _recorder;
    if (rec == null) return;
    setState(() => _recorder = null);
    if (!send) {
      await rec.cancel();
      await rec.dispose();
      return;
    }
    final result = await rec.finish();
    await rec.dispose();
    if (result == null || !mounted) return;
    final (path, seconds) = result;
    await _send(voice: Upload('file', path), seconds: seconds);
  }

  void _menu(Msg m) {
    if (m['pending'] == true) return;
    final file = (m['file'] as Map?)?.cast<String, dynamic>();
    final gone = m['deleted'] == true;
    final mine = [
      for (final r in (m['reactions'] as List?) ?? const [])
        if ((r as Map)['mine'] == true) '${r['kind']}',
    ];
    HapticFeedback.mediumImpact();
    showModalBottomSheet<void>(
      context: context,
      backgroundColor: Colors.transparent,
      builder: (sheet) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Glass(
            tint: .86,
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                if (!gone)
                  Padding(
                    padding: const EdgeInsets.fromLTRB(12, 4, 12, 8),
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.spaceAround,
                      children: [
                        for (final r in reactionKinds)
                          ReactionButton(
                            kind: r,
                            on: mine.contains(r),
                            onTap: () {
                              Navigator.pop(sheet);
                              _react(m, r);
                            },
                          ),
                      ],
                    ),
                  ),
                if (_allowed && !gone)
                  ListTile(
                    leading: const Icon(Icons.reply_rounded, color: Brand.maroon),
                    title: const Text('Reply'),
                    onTap: () {
                      Navigator.pop(sheet);
                      setState(() => _replyTo = m);
                      _focus.requestFocus();
                    },
                  ),
                if (!gone && '${m['body'] ?? ''}'.isNotEmpty)
                  ListTile(
                    leading: const Icon(Icons.copy_rounded, color: Brand.maroon),
                    title: const Text('Copy text'),
                    onTap: () {
                      Navigator.pop(sheet);
                      Clipboard.setData(ClipboardData(text: '${m['body']}'));
                      toast(context, 'Copied.');
                    },
                  ),
                if (file != null && m['kind'] == 'file')
                  ListTile(
                    leading: const Icon(Icons.open_in_new_rounded, color: Brand.maroon),
                    title: const Text('Open file'),
                    onTap: () {
                      Navigator.pop(sheet);
                      openPortalFile(context, '/portal/messages/files/${m['id']}/');
                    },
                  ),
                ListTile(
                  leading: const Icon(Icons.delete_outline_rounded, color: Brand.red),
                  title: const Text('Delete for me', style: TextStyle(color: Brand.red)),
                  onTap: () {
                    Navigator.pop(sheet);
                    _delete(m, everyone: false);
                  },
                ),
                if (m['can_unsend'] == true)
                  ListTile(
                    leading: const Icon(Icons.delete_forever_outlined, color: Brand.red),
                    title: const Text('Delete for everyone', style: TextStyle(color: Brand.red)),
                    onTap: () {
                      Navigator.pop(sheet);
                      _delete(m, everyone: true);
                    },
                  ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  // ─────────────────────────────────────────────────────────────
  // SCREEN
  // ─────────────────────────────────────────────────────────────
  @override
  Widget build(BuildContext context) {
    final sub = [_member['class_label'], _member['headline']].where((v) => '${v ?? ''}'.isNotEmpty).join('. ');
    return GlassScaffold(
      actions: [
        if (_messages != null && _messages!.isNotEmpty)
          IconButton(
            tooltip: 'Search in chat',
            onPressed: _search,
            icon: const Icon(Icons.search_rounded, color: Brand.maroon),
          ),
        if (_messages != null && _messages!.isNotEmpty)
          PopupMenuButton<String>(
            tooltip: 'More',
            icon: const Icon(Icons.more_vert_rounded, color: Brand.maroon),
            onSelected: (v) async {
              if (v == 'pin') {
                final done = await pinChat(context, _id, !_pinned, scope: _scope);
                if (done != null && mounted) setState(() => _pinned = done);
              } else {
                final done = await muteChat(context, _id, _muted, scope: _scope);
                if (done != null && mounted) setState(() => _muted = done);
              }
            },
            itemBuilder: (_) => [
              PopupMenuItem(value: 'pin', child: Text(_pinned ? 'Unpin' : 'Pin to the top')),
              PopupMenuItem(value: 'mute', child: Text(_muted ? 'Turn notifications on' : 'Mute')),
            ],
          ),
      ],
      titleWidget: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTap: _openInfo,
        child: Row(
          children: [
            Avatar(photo: '${_member['photo'] ?? ''}', initials: '${_member['initials'] ?? ''}', size: 34),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(
                    '${_member['name'] ?? ''}',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 15.5, fontWeight: FontWeight.w600),
                  ),
                  AnimatedSwitcher(
                    duration: const Duration(milliseconds: 200),
                    child: Text(
                      _typing
                          ? (widget.group && _status.isNotEmpty ? _status : 'typing')
                          : (_status.isNotEmpty ? _status : (sub.isNotEmpty ? sub : 'Photos, documents and links')),
                      key: ValueKey('$_typing$_status'),
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: TextStyle(fontSize: 11.5, color: _typing ? Brand.maroon : Brand.teal, fontWeight: _typing ? FontWeight.w600 : FontWeight.w400),
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
      body: Column(
        children: [
          if (widget.group && '${_member['about'] ?? ''}'.isNotEmpty)
            GestureDetector(
              onTap: _openInfo,
              child: Container(
                width: double.infinity,
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 8),
                color: Brand.cream,
                child: Text.rich(
                  TextSpan(
                    children: [
                      const TextSpan(
                        text: 'About  ',
                        style: TextStyle(fontWeight: FontWeight.w700, color: Brand.maroon),
                      ),
                      TextSpan(text: '${_member['about']}'),
                    ],
                  ),
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 12.5, color: Brand.ink),
                ),
              ),
            ),
          Expanded(child: _thread()),
          _composer(),
        ],
      ),
    );
  }

  Widget _thread() {
    final rows = _messages;
    if (rows == null) {
      if (_error != null) {
        return EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not open the conversation', text: _error, action: 'Try again', onAction: _load);
      }
      return ListView(
        reverse: true,
        padding: Layout.page(context, top: 12, bottom: 12),
        children: [
          for (var i = 0; i < 6; i++)
            Align(
              alignment: i.isEven ? Alignment.centerRight : Alignment.centerLeft,
              child: Padding(
                padding: const EdgeInsets.only(top: 10),
                child: Skeleton(height: 44, width: 150.0 + (i % 3) * 40, radius: 18),
              ),
            ),
        ],
      );
    }
    if (rows.isEmpty) {
      return Center(
        child: Padding(
          padding: Layout.page(context),
          child: Glass(
            child: EmptyState(
              icon: Icons.chat_bubble_outline_rounded,
              title: _allowed ? 'Say hello to ${_member['first_name'] ?? ''}' : 'Connect first',
              text: _allowed ? 'Your messages stay between the two of you.' : 'Messages open once ${_member['first_name'] ?? 'they'} accepts your invitation.',
            ),
          ),
        ),
      );
    }
    final pad = Layout.page(context, top: 0, bottom: 0);
    return ListView.builder(
      controller: _scroll,
      reverse: true,
      keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
      padding: const EdgeInsets.only(top: 12, bottom: 10),
      itemCount: rows.length + 1,
      itemBuilder: (context, i) {
        if (i == rows.length) {
          return _more
              ? const Padding(
                  padding: EdgeInsets.all(14),
                  child: Center(child: SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))),
                )
              : const SizedBox(height: 4);
        }
        final n = rows.length - 1 - i;
        final m = rows[n];
        final day = _day('${m['created_at'] ?? ''}');
        final newDay = n == 0 || _day('${rows[n - 1]['created_at'] ?? ''}') != day;
        return Padding(
          padding: pad,
          child: Column(
            children: [
              if (newDay) _DayLabel(day),
              _SwipeReply(
                key: m['id'] == _found ? _foundKey : ValueKey(m['id']),
                enabled: m['pending'] != true && m['deleted'] != true && _allowed,
                mine: m['mine'] == true,
                highlight: m['id'] == _found,
                onReply: () {
                  setState(() => _replyTo = m);
                  _focus.requestFocus();
                },
                child: _Bubble(
                  message: m,
                  onHold: () => _menu(m),
                  onReact: (kind) => _react(m, kind),
                  onOpenComment: (post) => Navigator.of(context).push(GlassRoute(builder: (_) => PostScreen(id: post, openComments: true))),
                ),
              ),
            ],
          ),
        );
      },
    );
  }

  static String _day(String iso) {
    final d = DateTime.tryParse(iso)?.toLocal();
    if (d == null) return '';
    final now = DateTime.now();
    if (d.year == now.year && d.month == now.month && d.day == now.day) return 'Today';
    final y = now.subtract(const Duration(days: 1));
    if (d.year == y.year && d.month == y.month && d.day == y.day) return 'Yesterday';
    const months = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
    return '${d.day} ${months[d.month - 1]} ${d.year}';
  }

  Widget _composer() {
    final bottom = MediaQuery.paddingOf(context).bottom;
    if (_messages != null && !_allowed) {
      return Padding(
        padding: EdgeInsets.fromLTRB(12, 6, 12, bottom + 10),
        child: Glass(
          padding: const EdgeInsets.all(14),
          child: Column(
            children: [
              Text('You can message ${_member['first_name'] ?? 'them'} once you are connected.', textAlign: TextAlign.center),
              const SizedBox(height: 10),
              ConnectButton(person: _member, onChanged: (_) => _load()),
            ],
          ),
        ),
      );
    }
    final quote = _replyTo != null
        ? ('Replying to ${_replyTo!['mine'] == true ? 'yourself' : _member['first_name'] ?? ''}', _preview(_replyTo!), () => setState(() => _replyTo = null))
        : _comment != null
        ? ('Comment by ${_comment!['author'] ?? ''}', '${_comment!['text'] ?? ''}', () => setState(() => _comment = null))
        : null;
    final canSend = _text.text.trim().isNotEmpty || _file != null || _comment != null;
    return Padding(
      padding: EdgeInsets.fromLTRB(10, 4, 10, bottom + 8),
      child: Glass(
        radius: 24,
        padding: const EdgeInsets.fromLTRB(4, 4, 4, 4),
        child: _recorder != null
            ? RecordingBar(recorder: _recorder!, onCancel: () => _stopVoice(send: false), onSend: () => _stopVoice(send: true))
            : Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (quote != null) _Chip(icon: Icons.reply_rounded, title: quote.$1, text: quote.$2, onClose: quote.$3),
                  if (_file != null)
                    _Chip(
                      icon: _fileLabel == 'Photo' ? Icons.photo_outlined : Icons.description_outlined,
                      title: _fileLabel,
                      text: '',
                      onClose: () => setState(() {
                        _file = null;
                        _fileLabel = '';
                      }),
                    ),
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.end,
                    children: [
                      IconButton(
                        tooltip: 'Attach',
                        onPressed: _attach,
                        icon: const Icon(Icons.attach_file_rounded, color: Brand.muted),
                      ),
                      Expanded(
                        child: TextField(
                          controller: _text,
                          focusNode: _focus,
                          minLines: 1,
                          maxLines: 5,
                          maxLength: 2000,
                          textCapitalization: TextCapitalization.sentences,
                          decoration: const InputDecoration(
                            hintText: 'Write a message',
                            counterText: '',
                            filled: false,
                            border: InputBorder.none,
                            enabledBorder: InputBorder.none,
                            focusedBorder: InputBorder.none,
                            contentPadding: EdgeInsets.symmetric(horizontal: 4, vertical: 12),
                          ),
                        ),
                      ),
                      Padding(
                        padding: const EdgeInsets.only(bottom: 2),
                        child: canSend
                            ? IconButton.filled(
                                tooltip: 'Send',
                                onPressed: _send,
                                style: IconButton.styleFrom(backgroundColor: Brand.maroon),
                                icon: const Icon(Icons.send_rounded, size: 20, color: Colors.white),
                              )
                            : IconButton(
                                tooltip: 'Record a voice note',
                                onPressed: _startVoice,
                                icon: const Icon(Icons.mic_none_rounded, color: Brand.maroon),
                              ),
                      ),
                    ],
                  ),
                ],
              ),
      ),
    );
  }

  static String _preview(Msg m) {
    final body = '${m['body'] ?? ''}';
    if (body.isNotEmpty) return body;
    return switch ('${m['kind']}') {
      'image' => 'Photo',
      'voice' => 'Voice note',
      'file' => '${(m['file'] as Map?)?['name'] ?? 'File'}',
      _ => m['comment'] != null ? 'Shared a comment' : '',
    };
  }
}

/// A message written without a connection, waiting to go out.
class _Waiting {
  _Waiting(this.temp, this.fields, this.file);

  final Msg temp;
  final Map<String, dynamic> fields;
  final Upload? file;
}

/// Drag a message to the right to reply to it, as on WhatsApp.
class _SwipeReply extends StatefulWidget {
  const _SwipeReply({super.key, required this.child, required this.onReply, required this.enabled, required this.mine, this.highlight = false});

  final Widget child;
  final VoidCallback onReply;
  final bool enabled;
  final bool mine;
  final bool highlight;

  @override
  State<_SwipeReply> createState() => _SwipeReplyState();
}

class _SwipeReplyState extends State<_SwipeReply> with SingleTickerProviderStateMixin {
  static const _reach = 64.0, _trigger = 48.0;
  late final AnimationController _back = AnimationController(vsync: this, duration: const Duration(milliseconds: 180))
    ..addListener(() => setState(() => _dx = _from * (1 - _back.value)));
  double _dx = 0, _from = 0;
  bool _armed = false;

  @override
  void dispose() {
    _back.dispose();
    super.dispose();
  }

  void _update(DragUpdateDetails d) {
    final next = (_dx + d.delta.dx).clamp(0.0, _reach);
    if (!_armed && next >= _trigger) HapticFeedback.selectionClick();
    setState(() {
      _dx = next;
      _armed = next >= _trigger;
    });
  }

  void _end(DragEndDetails _) {
    if (_armed) widget.onReply();
    _armed = false;
    _from = _dx;
    _back.forward(from: 0);
  }

  @override
  Widget build(BuildContext context) {
    final body = AnimatedContainer(
      duration: const Duration(milliseconds: 600),
      decoration: BoxDecoration(color: widget.highlight ? Brand.gold.withValues(alpha: .22) : Colors.transparent, borderRadius: BorderRadius.circular(14)),
      child: widget.child,
    );
    if (!widget.enabled) return body;
    return GestureDetector(
      behavior: HitTestBehavior.translucent,
      onHorizontalDragUpdate: _update,
      onHorizontalDragEnd: _end,
      child: Stack(
        alignment: Alignment.centerLeft,
        children: [
          Opacity(
            opacity: (_dx / _trigger).clamp(0.0, 1.0),
            child: const Padding(
              padding: EdgeInsets.only(left: 6),
              child: Icon(Icons.reply_rounded, size: 20, color: Brand.maroon),
            ),
          ),
          Transform.translate(offset: Offset(_dx, 0), child: body),
        ],
      ),
    );
  }
}

class _DayLabel extends StatelessWidget {
  const _DayLabel(this.label);

  final String label;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 12),
      child: Center(
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 3),
          decoration: BoxDecoration(color: Colors.white.withValues(alpha: .7), borderRadius: BorderRadius.circular(12)),
          child: Text(
            label,
            style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: Brand.muted),
          ),
        ),
      ),
    );
  }
}

class _Chip extends StatelessWidget {
  const _Chip({required this.icon, required this.title, required this.text, required this.onClose});

  final IconData icon;
  final String title;
  final String text;
  final VoidCallback onClose;

  @override
  Widget build(BuildContext context) {
    return Container(
      margin: const EdgeInsets.fromLTRB(8, 6, 4, 2),
      padding: const EdgeInsets.fromLTRB(10, 6, 0, 6),
      decoration: BoxDecoration(
        color: Brand.cream,
        borderRadius: BorderRadius.circular(12),
        border: const Border(left: BorderSide(color: Brand.maroon, width: 3)),
      ),
      child: Row(
        children: [
          Icon(icon, size: 16, color: Brand.maroon),
          const SizedBox(width: 8),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  title,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600),
                ),
                if (text.isNotEmpty)
                  Text(
                    text,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontSize: 12, color: Brand.muted),
                  ),
              ],
            ),
          ),
          IconButton(visualDensity: VisualDensity.compact, tooltip: 'Remove', onPressed: onClose, icon: const Icon(Icons.close_rounded, size: 18)),
        ],
      ),
    );
  }
}

class _Bubble extends StatelessWidget {
  const _Bubble({required this.message, required this.onHold, required this.onReact, required this.onOpenComment});

  final Msg message;
  final VoidCallback onHold;
  final ValueChanged<String> onReact;
  final ValueChanged<String> onOpenComment;

  @override
  Widget build(BuildContext context) {
    final m = message;
    final mine = m['mine'] == true;
    final gone = m['deleted'] == true;
    final pending = m['pending'] == true;
    final fg = mine ? Colors.white : Brand.ink;
    final soft = mine ? Colors.white.withValues(alpha: .75) : Brand.muted;
    final file = (m['file'] as Map?)?.cast<String, dynamic>();
    final reply = (m['reply_to'] as Map?)?.cast<String, dynamic>();
    final comment = (m['comment'] as Map?)?.cast<String, dynamic>();
    final share = (m['share'] as Map?)?.cast<String, dynamic>();
    final sender = (m['sender'] as Map?)?.cast<String, dynamic>();
    final body = '${m['body'] ?? ''}';
    final kind = '${m['kind'] ?? 'text'}';
    final when = DateTime.tryParse('${m['created_at'] ?? ''}')?.toLocal();
    final time = when == null ? '' : '${when.hour.toString().padLeft(2, '0')}:${when.minute.toString().padLeft(2, '0')}';
    final reactions = [for (final r in (m['reactions'] as List?) ?? const []) (r as Map).cast<String, dynamic>()];

    Widget quoteBox(String title, String text, {VoidCallback? onTap}) => GestureDetector(
      onTap: onTap,
      child: Container(
        width: double.infinity,
        margin: const EdgeInsets.only(bottom: 6),
        padding: const EdgeInsets.fromLTRB(8, 5, 8, 6),
        decoration: BoxDecoration(
          color: mine ? Colors.white.withValues(alpha: .14) : Brand.cream,
          borderRadius: BorderRadius.circular(10),
          border: Border(left: BorderSide(color: mine ? Colors.white : Brand.maroon, width: 3)),
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              title,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: fg),
            ),
            Text(
              text,
              maxLines: 3,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(fontSize: 12.5, color: soft),
            ),
          ],
        ),
      ),
    );

    final parts = gone
        ? <Widget>[
            Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Icon(Icons.block_rounded, size: 15, color: Brand.muted),
                const SizedBox(width: 6),
                Flexible(
                  child: Text(
                    mine ? 'You deleted this message' : 'This message was deleted',
                    style: const TextStyle(fontSize: 13.5, fontStyle: FontStyle.italic, color: Brand.muted),
                  ),
                ),
              ],
            ),
          ]
        : <Widget>[
            if (sender != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 3),
                child: Text(
                  '${sender['name'] ?? ''}',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: Brand.maroon),
                ),
              ),
            if (reply != null) quoteBox('${reply['who'] ?? ''}', '${reply['preview'] ?? ''}'),
            if (share != null)
              share['gone'] == true
                  ? quoteBox('Shared', 'This is no longer available.')
                  : quoteBox(
                      '${const {'post': 'Post', 'job': 'Job', 'mentor': 'Mentor'}[share['kind']] ?? 'Shared'}: ${share['title'] ?? ''}',
                      '${share['line'] ?? ''}',
                      onTap: () => openNote(context, {
                        'target': {'screen': share['kind'] == 'mentor' ? 'member' : share['kind'], 'id': share['id']},
                      }, (_) {}),
                    ),
            if (comment != null)
              quoteBox('Comment by ${comment['author'] ?? ''}', '${comment['text'] ?? ''}', onTap: () => onOpenComment('${comment['post']}')),
            if (file != null && kind == 'voice') VoiceNote(url: '${file['url']}', seconds: (file['seconds'] as int?) ?? 0, mine: mine),
            if (file != null && kind == 'file') DocCard(file: file, onTap: () => openPortalFile(context, '/portal/messages/files/${m['id']}/')),
            if (body.isNotEmpty)
              Padding(
                padding: EdgeInsets.only(top: file != null ? 6 : 0),
                child: Text.rich(
                  TextSpan(
                    style: TextStyle(color: fg, fontSize: 14.5, height: 1.4),
                    children: linkSpans(context, body, color: mine ? Colors.white : Brand.maroon),
                  ),
                ),
              ),
          ];

    final photo = !gone && file != null && kind == 'image';
    final dpr = MediaQuery.devicePixelRatioOf(context);
    final side = (MediaQuery.sizeOf(context).width * .66).clamp(180.0, 280.0);
    // A photo stands on its own with rounded corners, like WhatsApp, and
    // any words sent with it sit in a small bubble underneath.
    final bubble = photo
        ? Column(
            crossAxisAlignment: mine ? CrossAxisAlignment.end : CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              if (reply != null) SizedBox(width: side, child: quoteBox('${reply['who'] ?? ''}', '${reply['preview'] ?? ''}')),
              GestureDetector(
                onTap: pending ? null : () => Navigator.of(context).push(GlassRoute(builder: (_) => PhotoViewer(urls: ['${file['url']}']))),
                child: Container(
                  margin: const EdgeInsets.only(top: 4),
                  decoration: BoxDecoration(
                    borderRadius: BorderRadius.circular(16),
                    boxShadow: [BoxShadow(color: Brand.deep.withValues(alpha: .12), blurRadius: 12, offset: const Offset(0, 4))],
                  ),
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(16),
                    child: SizedBox(
                      width: side,
                      height: side * 1.2,
                      child: Stack(
                        fit: StackFit.expand,
                        children: [
                          if ('${file['local'] ?? ''}'.isNotEmpty)
                            Image.file(File('${file['local']}'), fit: BoxFit.cover, cacheWidth: (side * dpr).round())
                          else
                            AuthImage(url: '${file['thumb'] ?? ''}'.isNotEmpty ? '${file['thumb']}' : '${file['url']}', cacheWidth: (side * dpr).round()),
                          Positioned(
                            right: 6,
                            bottom: 6,
                            child: Container(
                              padding: const EdgeInsets.symmetric(horizontal: 7, vertical: 3),
                              decoration: BoxDecoration(color: Colors.black.withValues(alpha: .42), borderRadius: BorderRadius.circular(10)),
                              child: Row(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Text(time, style: const TextStyle(fontSize: 10.5, color: Colors.white)),
                                  if (mine) ...[
                                    const SizedBox(width: 3),
                                    Icon(
                                      pending ? Icons.schedule_rounded : (m['read'] == true ? Icons.done_all_rounded : Icons.done_rounded),
                                      size: 13,
                                      color: m['read'] == true ? Brand.gold : Colors.white,
                                    ),
                                  ],
                                ],
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
              if (body.isNotEmpty)
                Container(
                  constraints: BoxConstraints(maxWidth: side),
                  margin: const EdgeInsets.only(top: 4),
                  padding: const EdgeInsets.fromLTRB(12, 7, 12, 7),
                  decoration: BoxDecoration(color: mine ? Brand.maroon : Colors.white.withValues(alpha: .9), borderRadius: BorderRadius.circular(14)),
                  child: Text.rich(
                    TextSpan(
                      style: TextStyle(color: fg, fontSize: 14.5, height: 1.4),
                      children: linkSpans(context, body, color: mine ? Colors.white : Brand.maroon),
                    ),
                  ),
                ),
            ],
          )
        : Container(
            margin: const EdgeInsets.only(top: 4),
            padding: const EdgeInsets.fromLTRB(12, 8, 12, 6),
            decoration: BoxDecoration(
              color: gone ? Colors.white.withValues(alpha: .45) : (mine ? Brand.maroon : Colors.white.withValues(alpha: .86)),
              borderRadius: BorderRadius.only(
                topLeft: const Radius.circular(18),
                topRight: const Radius.circular(18),
                bottomLeft: Radius.circular(mine ? 18 : 4),
                bottomRight: Radius.circular(mine ? 4 : 18),
              ),
              border: gone ? Border.all(color: Brand.line) : (mine ? null : Border.all(color: Colors.white)),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.end,
              mainAxisSize: MainAxisSize.min,
              children: [
                Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: parts),
                const SizedBox(height: 3),
                Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(time, style: TextStyle(fontSize: 10.5, color: gone ? Brand.muted : soft)),
                    if (mine && !gone) ...[
                      const SizedBox(width: 4),
                      Icon(
                        pending ? Icons.schedule_rounded : (m['read'] == true ? Icons.done_all_rounded : Icons.done_rounded),
                        size: 14,
                        color: m['read'] == true ? Brand.gold : soft,
                      ),
                    ],
                  ],
                ),
              ],
            ),
          );

    return Align(
      alignment: mine ? Alignment.centerRight : Alignment.centerLeft,
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: MediaQuery.sizeOf(context).width * .78),
        child: GestureDetector(
          onLongPress: pending ? null : onHold,
          onDoubleTap: pending || gone ? null : () => onReact('love'),
          child: AnimatedOpacity(
            opacity: pending ? .6 : 1,
            duration: const Duration(milliseconds: 200),
            child: Column(
              crossAxisAlignment: mine ? CrossAxisAlignment.end : CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                bubble,
                AnimatedSize(
                  duration: const Duration(milliseconds: 180),
                  curve: Curves.easeOut,
                  alignment: mine ? Alignment.topRight : Alignment.topLeft,
                  child: reactions.isEmpty || gone
                      ? const SizedBox(width: 0, height: 0)
                      : Padding(
                          padding: const EdgeInsets.only(top: 3),
                          child: Wrap(
                            spacing: 4,
                            runSpacing: 4,
                            children: [for (final r in reactions) ReactionChip(reaction: r, onTap: () => onReact('${r['kind']}'))],
                          ),
                        ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
