import 'dart:async';

import 'package:material_ui/material_ui.dart';

import 'api.dart';
import 'layout.dart';
import 'saved.dart';
import 'tab_signal.dart';
import 'theme.dart';
import 'widgets.dart';

/// Loads one page. Returns the rows and whether more pages follow.
typedef PageFetch<T> = Future<(List<T>, bool)> Function(int page);

/// A list that grows a page at a time. Every list in the app that can grow
/// uses this, so none of them loads everything at once.
class Pager<T> extends ChangeNotifier {
  /// With [saveAs] the first page is kept on the phone: the next time the
  /// list opens it shows that copy at once and refreshes behind it. It
  /// returns the name to keep it under, or null while a search or filter
  /// is on, so only the plain list is kept.
  Pager(this._fetch, {this.saveAs});

  final PageFetch<T> _fetch;
  final String? Function()? saveAs;
  bool _restored = false;

  List<T>? items;
  bool more = false;
  bool busy = false;
  String? error;

  int _page = 0;
  int _run = 0;
  bool _gone = false;

  /// Starts again from the first page. A load still running is forgotten.
  Future<void> reload() async {
    final run = ++_run;
    error = null;
    busy = true;
    final key = saveAs?.call();
    if (key != null && items == null && !_restored) {
      _restored = true;
      final copy = await Saved.read(key);
      if (run == _run && items == null && copy is Map && copy['items'] is List) {
        items = [for (final r in copy['items'] as List) r as T];
        more = copy['more'] == true;
        _page = 1;
      }
    }
    _tell();
    try {
      final (rows, next) = await _fetch(1);
      if (run != _run) return;
      items = rows;
      more = next;
      _page = 1;
      if (key != null) Saved.write(key, {'items': rows, 'more': next});
    } on ApiError catch (e) {
      // With a saved copy on screen the list stays usable offline.
      if (run == _run && items == null) error = e.message;
    } finally {
      if (run == _run) {
        busy = false;
        _tell();
      }
    }
  }

  /// Adds the next page when there is one.
  Future<void> next() async {
    if (!more || busy || items == null) return;
    final run = _run;
    error = null;
    busy = true;
    _tell();
    try {
      final (rows, next) = await _fetch(_page + 1);
      if (run != _run) return;
      items = [...?items, ...rows];
      more = next;
      _page += 1;
    } on ApiError catch (e) {
      if (run == _run) error = e.message;
    } finally {
      if (run == _run) {
        busy = false;
        _tell();
      }
    }
  }

  /// Forgets the rows, so the list loads again the next time it shows.
  void clear() {
    _run++;
    items = null;
    more = false;
    busy = false;
    error = null;
    _tell();
  }

  /// Changes the rows in place, for example after removing one.
  void change(void Function(List<T> rows) edit) {
    final rows = items;
    if (rows == null) return;
    edit(rows);
    _tell();
  }

  void _tell() {
    if (!_gone) notifyListeners();
  }

  @override
  void dispose() {
    _gone = true;
    super.dispose();
  }
}

/// A vertical list for a [Pager]: skeletons while the first page loads, an
/// empty or offline state, the rows, and the next page as you near the end.
class PagedList<T> extends StatefulWidget {
  const PagedList({
    super.key,
    required this.pager,
    required this.itemBuilder,
    required this.empty,
    this.header = const [],
    this.skeletonHeight = 76,
    this.errorTitle = 'Could not load this list',
    this.gap = 10,
  });

  final Pager<T> pager;
  final Widget Function(BuildContext context, T item, int index) itemBuilder;
  final Widget empty;
  final List<Widget> header;
  final double skeletonHeight;
  final String errorTitle;
  final double gap;

  @override
  State<PagedList<T>> createState() => _PagedListState<T>();
}

class _PagedListState<T> extends State<PagedList<T>> with TabReselect<PagedList<T>> {
  final _scroll = ScrollController();
  final _refresh = GlobalKey<RefreshIndicatorState>();

  @override
  void onReselect() => toTopAndRefresh(_scroll, _refresh);

  @override
  void initState() {
    super.initState();
    widget.pager.addListener(_changed);
    _scroll.addListener(_nearEnd);
  }

  @override
  void didUpdateWidget(PagedList<T> old) {
    super.didUpdateWidget(old);
    if (old.pager != widget.pager) {
      old.pager.removeListener(_changed);
      widget.pager.addListener(_changed);
    }
  }

  @override
  void dispose() {
    widget.pager.removeListener(_changed);
    _scroll.dispose();
    super.dispose();
  }

  void _changed() {
    if (!mounted) return;
    setState(() {});
    // A short first page may not fill the screen, so nothing would scroll.
    WidgetsBinding.instance.addPostFrameCallback((_) => _nearEnd());
  }

  void _nearEnd() {
    if (!mounted || !_scroll.hasClients) return;
    final pager = widget.pager;
    // The next page starts loading at 70 percent of the list, so the end is
    // rarely reached before it arrives.
    final p = _scroll.position;
    final near = p.extentAfter < 600 || p.pixels >= p.maxScrollExtent * .7;
    if (pager.more && !pager.busy && pager.error == null && near) pager.next();
  }

  @override
  Widget build(BuildContext context) {
    final pager = widget.pager;
    final items = pager.items;
    final pad = Layout.page(context, top: 0, bottom: 0);
    final rows = <Widget>[...widget.header];
    if (items == null) {
      if (pager.error != null) {
        rows.add(Padding(
          padding: pad.copyWith(top: 14),
          child: EmptyState(icon: Icons.wifi_off_rounded, title: widget.errorTitle, text: pager.error, action: 'Try again', onAction: pager.reload),
        ));
      } else {
        for (var i = 0; i < 4; i++) {
          rows.add(Padding(padding: pad.copyWith(top: widget.gap), child: Skeleton(height: widget.skeletonHeight, radius: 20)));
        }
      }
    } else if (items.isEmpty) {
      rows.add(Padding(padding: pad.copyWith(top: 14), child: widget.empty));
    }
    final count = items?.length ?? 0;
    return RefreshIndicator(
      key: _refresh,
      color: Brand.maroon,
      onRefresh: pager.reload,
      child: ListView.builder(
        controller: _scroll,
        physics: const AlwaysScrollableScrollPhysics(parent: BouncingScrollPhysics()),
        keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
        padding: EdgeInsets.only(bottom: MediaQuery.paddingOf(context).bottom + 24),
        itemCount: rows.length + count + 1,
        itemBuilder: (context, i) {
          if (i < rows.length) return rows[i];
          final n = i - rows.length;
          if (n < count) {
            return Padding(padding: pad.copyWith(top: widget.gap), child: widget.itemBuilder(context, items![n], n));
          }
          return _Footer(pager: pager);
        },
      ),
    );
  }
}

class _Footer extends StatelessWidget {
  const _Footer({required this.pager});

  final Pager<Object?> pager;

  @override
  Widget build(BuildContext context) {
    if (pager.items == null || pager.items!.isEmpty) return const SizedBox.shrink();
    if (pager.busy) {
      return const Padding(
        padding: EdgeInsets.all(18),
        child: Center(child: SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2))),
      );
    }
    if (pager.error != null) {
      return Padding(
        padding: const EdgeInsets.all(12),
        child: Center(child: TextButton.icon(onPressed: pager.next, icon: const Icon(Icons.refresh_rounded, size: 18), label: const Text('Load more'))),
      );
    }
    return const SizedBox(height: 8);
  }
}

/// The search box above a list. It waits for a short pause in typing
/// before it searches, and keeps its text when the list is rebuilt.
class ListSearch extends StatefulWidget {
  const ListSearch({super.key, required this.hint, required this.onSearch, this.initial = '', this.trailing});

  final String hint;
  final ValueChanged<String> onSearch;
  final String initial;
  final Widget? trailing;

  @override
  State<ListSearch> createState() => _ListSearchState();
}

class _ListSearchState extends State<ListSearch> {
  late final TextEditingController _text = TextEditingController(text: widget.initial);
  Timer? _wait;

  @override
  void dispose() {
    _wait?.cancel();
    _text.dispose();
    super.dispose();
  }

  void _changed(String value) {
    _wait?.cancel();
    _wait = Timer(const Duration(milliseconds: 380), () => widget.onSearch(value.trim()));
  }

  @override
  Widget build(BuildContext context) {
    return SearchBox(controller: _text, hint: widget.hint, onChanged: _changed, trailing: widget.trailing);
  }
}
