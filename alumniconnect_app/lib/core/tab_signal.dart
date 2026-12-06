import 'package:material_ui/material_ui.dart';

/// Fires when the person taps the tab they are already on.
class TabTap extends ChangeNotifier {
  void fire() => notifyListeners();
}

/// Gives the lists inside one tab the signal for that tab. Screens opened
/// on top of the tabs are outside it, so they are left alone.
class TabSignal extends InheritedWidget {
  const TabSignal({super.key, required this.signal, required super.child});

  final Listenable signal;

  static Listenable? of(BuildContext context) => context.dependOnInheritedWidgetOfExactType<TabSignal>()?.signal;

  @override
  bool updateShouldNotify(TabSignal oldWidget) => oldWidget.signal != signal;
}

/// For a tab's list: tapping the tab again scrolls to the top and refreshes.
mixin TabReselect<T extends StatefulWidget> on State<T> {
  Listenable? _signal;

  void onReselect();

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final signal = TabSignal.of(context);
    if (signal != _signal) {
      _signal?.removeListener(_fired);
      _signal = signal;
      _signal?.addListener(_fired);
    }
  }

  void _fired() {
    if (mounted) onReselect();
  }

  @override
  void dispose() {
    _signal?.removeListener(_fired);
    super.dispose();
  }
}

/// Glides back to the top, then shows the pull to refresh spinner and loads.
Future<void> toTopAndRefresh(ScrollController scroll, GlobalKey<RefreshIndicatorState> refresh) async {
  if (scroll.hasClients && scroll.offset > 0) {
    await scroll.animateTo(0, duration: const Duration(milliseconds: 450), curve: Curves.easeOutCubic);
  }
  await refresh.currentState?.show();
}
