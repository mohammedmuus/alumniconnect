import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/paging.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../feed/post_card.dart';
import '../jobs/job_screen.dart';
import '../jobs/jobs_screen.dart';

/// Saved posts and jobs in named folders, like Instagram collections.
/// Long press a folder to rename or delete it; "Folder" on an item moves it.
class SavedScreen extends StatefulWidget {
  const SavedScreen({super.key, this.kind = 'posts'});

  final String kind;

  @override
  State<SavedScreen> createState() => _SavedScreenState();
}

class _SavedScreenState extends State<SavedScreen> {
  late String _kind = widget.kind;

  /// '' for everything, 'none' for items in no folder, or a folder id.
  String _folder = '';
  List<Map<String, dynamic>> _folders = const [];

  late final Pager<Map<String, dynamic>> _pager = Pager((page) async {
    final data = await SessionScope.read(context).api.get('/saved/', query: {'kind': _kind, 'page': '$page', if (_folder.isNotEmpty) 'folder': _folder});
    final rows = [for (final r in (data[_kind] as List?) ?? const []) Map<String, dynamic>.from(r as Map)];
    return (rows, data['has_more'] == true);
  });

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _loadFolders();
      _pager.reload();
    });
  }

  @override
  void dispose() {
    _pager.dispose();
    super.dispose();
  }

  Api get _api => SessionScope.read(context).api;

  Future<void> _loadFolders() async {
    try {
      final data = await _api.get('/saved/folders/');
      if (mounted) setState(() => _folders = [for (final f in (data['folders'] as List?) ?? const []) Map<String, dynamic>.from(f as Map)]);
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  void _show({String? kind, String? folder}) {
    setState(() {
      _kind = kind ?? _kind;
      _folder = folder ?? _folder;
    });
    _pager.reload();
  }

  Future<String?> _askName(String title, {String start = ''}) {
    final ctrl = TextEditingController(text: start);
    return showDialog<String>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(title),
        content: TextField(
          controller: ctrl,
          autofocus: true,
          maxLength: 40,
          decoration: const InputDecoration(hintText: 'For example, Job ideas'),
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(context, ctrl.text.trim()), child: const Text('Save')),
        ],
      ),
    ).whenComplete(ctrl.dispose);
  }

  Future<void> _newFolder() async {
    final name = await _askName('New folder');
    if (name == null || name.isEmpty || !mounted) return;
    try {
      final data = await _api.post('/saved/folders/', body: {'name': name});
      if (!mounted) return;
      toast(context, '${data['message'] ?? ''}');
      await _loadFolders();
      _show(folder: '${(data['folder'] as Map?)?['id'] ?? ''}');
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _folderMenu(Map<String, dynamic> f) async {
    final pick = await showModalBottomSheet<String>(
      context: context,
      backgroundColor: Colors.transparent,
      builder: (context) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Glass(
            padding: const EdgeInsets.symmetric(vertical: 6),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                ListTile(
                  leading: const Icon(Icons.edit_outlined, color: Brand.maroon),
                  title: const Text('Rename'),
                  onTap: () => Navigator.pop(context, 'rename'),
                ),
                ListTile(
                  leading: const Icon(Icons.delete_outline_rounded, color: Brand.red),
                  title: const Text('Delete folder', style: TextStyle(color: Brand.red)),
                  subtitle: const Text('What is in it stays saved.'),
                  onTap: () => Navigator.pop(context, 'delete'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
    if (pick == null || !mounted) return;
    try {
      if (pick == 'rename') {
        final name = await _askName('Rename folder', start: '${f['name'] ?? ''}');
        if (name == null || name.isEmpty || !mounted) return;
        await _api.post('/saved/folders/${f['id']}/', body: {'name': name});
      } else {
        await _api.delete('/saved/folders/${f['id']}/');
        if (_folder == '${f['id']}') _folder = '';
      }
      await _loadFolders();
      _pager.reload();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _move(Map<String, dynamic> item) async {
    final pick = await showModalBottomSheet<String>(
      context: context,
      backgroundColor: Colors.transparent,
      isScrollControlled: true,
      builder: (context) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: ConstrainedBox(
            constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * .6),
            child: Glass(
              padding: const EdgeInsets.symmetric(vertical: 6),
              child: ListView(
                shrinkWrap: true,
                children: [
                  const Padding(
                    padding: EdgeInsets.fromLTRB(16, 10, 16, 6),
                    child: Text('Move to', style: TextStyle(fontWeight: FontWeight.w600)),
                  ),
                  ListTile(
                    leading: const Icon(Icons.bookmark_border_rounded, color: Brand.maroon),
                    title: const Text('Not in a folder'),
                    onTap: () => Navigator.pop(context, 'none'),
                  ),
                  for (final f in _folders)
                    ListTile(
                      leading: const Icon(Icons.folder_outlined, color: Brand.maroon),
                      title: Text('${f['name']}'),
                      onTap: () => Navigator.pop(context, '${f['id']}'),
                    ),
                  ListTile(
                    leading: const Icon(Icons.create_new_folder_outlined, color: Brand.maroon),
                    title: const Text('New folder'),
                    onTap: () => Navigator.pop(context, 'new'),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
    if (pick == null || !mounted) return;
    var folder = pick;
    try {
      if (pick == 'new') {
        final name = await _askName('New folder');
        if (name == null || name.isEmpty || !mounted) return;
        final data = await _api.post('/saved/folders/', body: {'name': name});
        folder = '${(data['folder'] as Map?)?['id'] ?? ''}';
      }
      final data = await _api.post(
        '/saved/move/',
        body: {'kind': _kind == 'jobs' ? 'job' : 'post', 'id': '${item['id']}', 'folder': folder == 'none' ? null : folder},
      );
      if (!mounted) return;
      toast(context, '${data['message'] ?? 'Moved.'}');
      await _loadFolders();
      _pager.reload();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final pad = Layout.page(context, top: 0, bottom: 0);
    final count = _kind == 'jobs' ? 'jobs' : 'posts';
    return GlassScaffold(
      title: 'Saved',
      actions: [
        IconButton(
          tooltip: 'New folder',
          onPressed: _newFolder,
          icon: const Icon(Icons.create_new_folder_outlined, color: Brand.maroon),
        ),
      ],
      body: PagedList<Map<String, dynamic>>(
        pager: _pager,
        gap: 10,
        skeletonHeight: 120,
        errorTitle: 'Could not load what you saved',
        header: [
          Padding(
            padding: pad.copyWith(top: 10),
            child: Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                FilterChipItem(
                  label: 'Posts',
                  on: _kind == 'posts',
                  onTap: () => _show(kind: 'posts'),
                ),
                FilterChipItem(
                  label: 'Jobs',
                  on: _kind == 'jobs',
                  onTap: () => _show(kind: 'jobs'),
                ),
              ],
            ),
          ),
          Padding(
            padding: pad.copyWith(top: 8),
            child: Wrap(
              spacing: 6,
              runSpacing: 6,
              children: [
                FilterChipItem(
                  label: 'All',
                  on: _folder.isEmpty,
                  onTap: () => _show(folder: ''),
                ),
                FilterChipItem(
                  label: 'Not in a folder',
                  on: _folder == 'none',
                  onTap: () => _show(folder: 'none'),
                ),
                for (final f in _folders)
                  GestureDetector(
                    onLongPress: () => _folderMenu(f),
                    child: FilterChipItem(
                      label: '${f['name']} ${f[count] ?? 0}',
                      on: _folder == '${f['id']}',
                      onTap: () => _show(folder: '${f['id']}'),
                    ),
                  ),
              ],
            ),
          ),
        ],
        empty: Glass(
          child: EmptyState(
            icon: Icons.bookmark_border_rounded,
            title: _folder.isNotEmpty && _folder != 'none' ? 'This folder is empty' : (_kind == 'jobs' ? 'No saved jobs' : 'No saved posts'),
            text: _folder.isNotEmpty && _folder != 'none' ? 'Tap Folder on a saved item to move it here.' : 'Tap Save to keep something here.',
          ),
        ),
        itemBuilder: (context, item, i) => Column(
          crossAxisAlignment: CrossAxisAlignment.end,
          children: [
            TextButton.icon(
              onPressed: () => _move(item),
              style: TextButton.styleFrom(visualDensity: VisualDensity.compact, foregroundColor: Brand.maroon),
              icon: const Icon(Icons.drive_file_move_outline, size: 17),
              label: const Text('Folder'),
            ),
            if (_kind == 'jobs')
              JobCard(
                job: item,
                onTap: () async {
                  await Navigator.of(context).push(GlassRoute(builder: (_) => JobScreen(id: item['id'] as int)));
                  if (mounted) _pager.reload();
                },
              )
            else
              PostCard(key: ValueKey('sv${item['id']}'), post: item, onRemoved: _pager.reload),
          ],
        ),
      ),
    );
  }
}
