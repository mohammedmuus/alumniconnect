import 'package:file_picker/file_picker.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/api.dart';
import '../../core/forms.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/money.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../feed/feed_widgets.dart';
import '../messages/chat_screen.dart';
import '../people/person_tap.dart';
import '../work/hiring_board.dart';
import 'job_form.dart';
import '../messages/share_sheet.dart';

const _cvLimit = 5 * 1024 * 1024;

/// One job: the role, saving it, applying with your profile and a CV, and
/// for the person who posted it, editing, closing and the applicants.
class JobScreen extends StatefulWidget {
  const JobScreen({super.key, required this.id});

  final int id;

  @override
  State<JobScreen> createState() => _JobScreenState();
}

class _JobScreenState extends State<JobScreen> {
  Map<String, dynamic>? _data;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final data = await SessionScope.read(context).api.get('/jobs/${widget.id}/');
      if (mounted) setState(() => _data = data);
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Map<String, dynamic> get _job => (_data?['job'] as Map?)?.cast<String, dynamic>() ?? const {};
  String get _savedCv => '${_data?['saved_cv'] ?? ''}';

  Future<void> _call(Future<Map<String, dynamic>> Function() run) async {
    try {
      final data = await run();
      if (!mounted) return;
      final message = '${data['message'] ?? ''}';
      if (message.isNotEmpty) toast(context, message);
      await _load();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _apply() async {
    final sent = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _ApplySheet(job: _job, savedCv: _savedCv),
    );
    if (sent == true && mounted) await _load();
  }

  /// LinkedIn style one tap: the profile and the saved CV go straight away.
  Future<void> _applyNow() async {
    await _call(() => SessionScope.read(context).api.post('/jobs/${widget.id}/apply/', body: {'use_saved': '1'}));
  }

  Future<void> _withdraw() async {
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Withdraw your application?'),
        content: const Text('The person who posted the job will no longer see it.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Keep')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Withdraw')),
        ],
      ),
    );
    if (yes == true && mounted) await _call(() => SessionScope.read(context).api.delete('/jobs/${widget.id}/apply/'));
  }

  Future<void> _delete() async {
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text('Delete ${_job['title']}?'),
        content: const Text('Applicants are told the job is no longer open. This cannot be undone.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Keep')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: Brand.red),
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (yes != true || !mounted) return;
    try {
      final data = await SessionScope.read(context).api.delete('/jobs/${widget.id}/');
      if (!mounted) return;
      toast(context, '${data['message'] ?? ''}');
      Navigator.of(context).pop();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _openLink(String link) async {
    final target = link.contains('@') && !link.startsWith('http') ? 'mailto:$link' : (link.startsWith('http') ? link : 'https://$link');
    await launchUrl(Uri.parse(target), mode: LaunchMode.externalApplication);
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    final j = _job;
    final tt = Theme.of(context).textTheme;
    return GlassScaffold(
      title: data == null ? 'Job' : '${j['title'] ?? ''}',
      actions: [
        if (data != null && j['status'] == 'open')
          IconButton(
            tooltip: 'Share',
            onPressed: () => shareOptions(context, kind: 'job', id: '${widget.id}'),
            icon: const Icon(Icons.ios_share_rounded, color: Brand.maroon),
          ),
        if (data != null && j['mine'] != true && j['status'] == 'open')
          IconButton(
            tooltip: j['saved'] == true ? 'Remove from saved' : 'Save',
            onPressed: () => _call(() => SessionScope.read(context).api.post('/jobs/${widget.id}/save/')),
            icon: Icon(j['saved'] == true ? Icons.bookmark_rounded : Icons.bookmark_border_rounded, color: Brand.maroon),
          ),
      ],
      body: data == null
          ? (_error != null
                ? EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not open the job', text: _error, action: 'Try again', onAction: _load)
                : const Center(child: CircularProgressIndicator(strokeWidth: 2)))
          : RefreshIndicator(
              color: Brand.maroon,
              onRefresh: _load,
              child: ListView(
                padding: Layout.page(context, top: 12, bottom: MediaQuery.paddingOf(context).bottom + 28),
                children: [
                  Glass(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('${j['title'] ?? ''}', style: tt.headlineSmall),
                        const SizedBox(height: 4),
                        Text(
                          [j['workplace'], j['location']].where((v) => '${v ?? ''}'.isNotEmpty).join('. '),
                          style: tt.bodyMedium?.copyWith(color: Brand.text2),
                        ),
                        const SizedBox(height: 10),
                        Wrap(
                          spacing: 6,
                          runSpacing: 4,
                          children: [
                            StatusPill('${j['kind_label'] ?? ''}', color: Brand.teal),
                            StatusPill('${j['work_mode_label'] ?? ''}', color: Brand.muted),
                            if (j['closes_on'] != null) StatusPill('Closes ${dateLabel('${j['closes_on']}')}', color: Brand.brass),
                            if (j['status'] != 'open') const StatusPill('Closed', color: Brand.red),
                          ],
                        ),
                        if (j['owner'] != null) ...[
                          const SizedBox(height: 12),
                          Row(
                            children: [
                              PersonAvatar(person: (j['owner'] as Map).cast<String, dynamic>(), size: 30),
                              const SizedBox(width: 8),
                              Expanded(child: Text('Shared by ${(j['owner'] as Map)['name']}', style: tt.bodySmall)),
                              if (data['can_message_owner'] == true)
                                TextButton(
                                  onPressed: () =>
                                      Navigator.of(context).push(GlassRoute(builder: (_) => ChatScreen(person: (j['owner'] as Map).cast<String, dynamic>()))),
                                  child: const Text('Message'),
                                ),
                            ],
                          ),
                        ],
                      ],
                    ),
                  ),
                  const SizedBox(height: 12),
                  Glass(blur: false, child: RichBody(body: {'raw': '${j['description'] ?? ''}'})),
                  const SizedBox(height: 12),
                  if (j['mine'] == true) _owner(j) else _applyBox(data, j),
                ],
              ),
            ),
    );
  }

  Widget _applyBox(Map<String, dynamic> data, Map<String, dynamic> j) {
    final applied = (data['applied'] as Map?)?.cast<String, dynamic>();
    final tt = Theme.of(context).textTheme;
    final link = '${j['apply_link'] ?? ''}';
    return Glass(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (applied != null) ...[
            Row(
              children: [
                const Icon(Icons.check_circle_rounded, color: Brand.teal, size: 20),
                const SizedBox(width: 8),
                Expanded(
                  child: Text('You applied ${dateLabel('${applied['created_at']}')}', style: const TextStyle(fontWeight: FontWeight.w600)),
                ),
                StatusPill('${applied['status_label'] ?? ''}', color: Brand.teal),
              ],
            ),
            if ('${applied['note'] ?? ''}'.isNotEmpty) ...[const SizedBox(height: 8), Text('${applied['note']}', style: tt.bodySmall)],
            const SizedBox(height: 10),
            TextButton(
              onPressed: _withdraw,
              child: const Text('Withdraw application', style: TextStyle(color: Brand.red)),
            ),
          ] else if (j['status'] == 'open') ...[
            if (_savedCv.isNotEmpty) ...[
              BusyButton(label: 'Apply now', icon: Icons.send_rounded, onPressed: _applyNow),
              const SizedBox(height: 4),
              TextButton(onPressed: _apply, child: const Text('Add a note or another CV')),
              Text('Sends your profile and your saved CV, $_savedCv.', textAlign: TextAlign.center, style: tt.bodySmall),
            ] else ...[
              BusyButton(label: 'Apply with my profile', icon: Icons.send_rounded, onPressed: _apply),
              const SizedBox(height: 6),
              Text('The person who posted the job sees your profile and your CV if you add one.', textAlign: TextAlign.center, style: tt.bodySmall),
            ],
          ] else
            Text('This job is closed.', textAlign: TextAlign.center, style: tt.bodyMedium),
          if (link.isNotEmpty && j['status'] == 'open') ...[
            const SizedBox(height: 8),
            TextButton.icon(
              onPressed: () => _openLink(link),
              icon: const Icon(Icons.open_in_new_rounded, size: 18),
              label: const Text('Also apply by link or email'),
            ),
          ],
        ],
      ),
    );
  }

  Widget _owner(Map<String, dynamic> j) {
    final open = j['status'] == 'open';
    return Glass(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Column(
        children: [
          ListTile(
            leading: const Icon(Icons.groups_outlined, color: Brand.maroon),
            title: const Text('Applicants'),
            subtitle: Text('${j['applicants'] ?? 0} applied'),
            onTap: () => Navigator.of(context).push(GlassRoute(builder: (_) => HiringBoardScreen(jobId: widget.id))),
          ),
          ListTile(
            leading: const Icon(Icons.edit_outlined, color: Brand.maroon),
            title: const Text('Edit'),
            onTap: () async {
              final saved = await Navigator.of(context).push<bool>(GlassRoute(builder: (_) => JobForm(job: j)));
              if (saved == true && mounted) await _load();
            },
          ),
          ListTile(
            leading: Icon(open ? Icons.lock_outline_rounded : Icons.lock_open_rounded, color: Brand.maroon),
            title: Text(open ? 'Close the job' : 'Open the job again'),
            onTap: () => _call(() => SessionScope.read(context).api.post('/jobs/${widget.id}/toggle/')),
          ),
          ListTile(
            leading: const Icon(Icons.delete_outline_rounded, color: Brand.red),
            title: const Text('Delete'),
            onTap: _delete,
          ),
        ],
      ),
    );
  }
}

class _ApplySheet extends StatefulWidget {
  const _ApplySheet({required this.job, this.savedCv = ''});

  final Map<String, dynamic> job;
  final String savedCv;

  @override
  State<_ApplySheet> createState() => _ApplySheetState();
}

class _ApplySheetState extends State<_ApplySheet> {
  final _note = TextEditingController();
  Upload? _cv;
  String _cvName = '';
  String? _error;
  bool _keep = true;
  late String _saved = widget.savedCv;

  Future<void> _forget() async {
    try {
      await SessionScope.read(context).api.delete('/me/cv/');
      if (mounted) setState(() => _saved = '');
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  @override
  void dispose() {
    _note.dispose();
    super.dispose();
  }

  Future<void> _pick() async {
    try {
      final f = await FilePicker.pickFile(type: FileType.custom, allowedExtensions: const ['pdf', 'docx']);
      if (f == null) return;
      final bytes = await f.readAsBytes();
      if (!mounted) return;
      if (bytes.length > _cvLimit) {
        setState(() => _error = 'Choose a CV smaller than 5 MB.');
        return;
      }
      setState(() {
        _cv = Upload.bytes('cv', bytes, f.name);
        _cvName = f.name;
        _error = null;
      });
    } on PlatformException {
      if (mounted) setState(() => _error = 'The file could not be opened. Please allow access and try again.');
    }
  }

  Future<void> _send() async {
    try {
      final fields = {'note': _note.text.trim(), if (_cv != null && _keep) 'keep_cv': '1', if (_cv == null && _saved.isNotEmpty) 'use_saved': '1'};
      final data = await SessionScope.read(context).api.multipart('/jobs/${widget.job['id']}/apply/', fields, [?_cv]);
      if (!mounted) return;
      toast(context, '${data['message'] ?? 'Your application is sent.'}');
      Navigator.pop(context, true);
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Glass(
            tint: .9,
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text('Apply for ${widget.job['title']}', style: Theme.of(context).textTheme.titleLarge),
                const SizedBox(height: 12),
                if (_error != null) ...[Notice(_error!), const SizedBox(height: 10)],
                AreaField(controller: _note, label: 'A short note (optional)', maxLength: 800, lines: 3),
                const SizedBox(height: 4),
                if (_saved.isNotEmpty && _cv == null)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Row(
                      children: [
                        const Icon(Icons.description_outlined, size: 18, color: Brand.maroon),
                        const SizedBox(width: 8),
                        Expanded(child: Text('Saved CV: $_saved', maxLines: 1, overflow: TextOverflow.ellipsis)),
                        TextButton(onPressed: _forget, child: const Text('Remove')),
                      ],
                    ),
                  ),
                OutlinedButton.icon(
                  onPressed: _pick,
                  icon: Icon(_cv == null ? Icons.upload_file_rounded : Icons.check_rounded, size: 18),
                  label: Text(
                    _cv != null ? _cvName : (_saved.isNotEmpty ? 'Send a different CV' : 'Add a CV (PDF or Word, up to 5 MB)'),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                  ),
                ),
                if (_cv != null)
                  CheckboxListTile(
                    value: _keep,
                    onChanged: (v) => setState(() => _keep = v ?? true),
                    contentPadding: EdgeInsets.zero,
                    dense: true,
                    controlAffinity: ListTileControlAffinity.leading,
                    title: const Text('Keep this CV for one tap applications'),
                  ),
                const SizedBox(height: 14),
                BusyButton(label: 'Send application', onPressed: _send),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
