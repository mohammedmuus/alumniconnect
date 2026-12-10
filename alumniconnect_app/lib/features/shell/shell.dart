import 'dart:async';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/shield.dart';
import '../auth/pin_screens.dart';
import '../../core/alerts.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/pulse.dart';
import '../../core/tab_signal.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../../core/push.dart';
import '../account/more_tab.dart';
import '../approvals/approvals_screen.dart';
import '../events/events_tab.dart';
import '../feed/feed_tab.dart';
import '../mentoring/mentoring_tab.dart';
import '../network/network_tab.dart';
import '../notifications/notifications_screen.dart';
import 'tour.dart';

class NavTab {
  const NavTab(this.label, this.icon, this.selected);

  final String label;
  final IconData icon;
  final IconData selected;
}

const navTabs = [
  NavTab('Home', Icons.home_outlined, Icons.home_rounded),
  NavTab('Events', Icons.event_outlined, Icons.event_rounded),
  NavTab('Network', Icons.people_outline_rounded, Icons.people_rounded),
  NavTab('Careers', Icons.work_outline_rounded, Icons.work_rounded),
  NavTab('Me', Icons.person_outline_rounded, Icons.person_rounded),
];

/// Network sits in the middle of the bar and is drawn a little larger.
const centreTab = 2;

/// The signed in app: a floating glass bar at the bottom on phones, a glass
/// side rail on wide or short landscape windows. No menu drawer.
class Shell extends StatefulWidget {
  const Shell({super.key});

  @override
  State<Shell> createState() => _ShellState();
}

class _ShellState extends State<Shell> with SingleTickerProviderStateMixin {
  int _index = 0;
  late final Pulse _pulse = Pulse(SessionScope.read(context).api);
  StreamSubscription<Map<String, dynamic>>? _alerts;
  OverlayEntry? _banner;
  Timer? _bannerTimer;
  final _visited = <int>{0};
  // Global keys keep each tab's state while the switch effect moves it around.
  final _keys = List.generate(navTabs.length, (_) => GlobalKey());
  late final AnimationController _switch = AnimationController(vsync: this, duration: const Duration(milliseconds: 260), value: 1);
  late final Animation<double> _fade = CurvedAnimation(parent: _switch, curve: Curves.easeOut);
  late final Animation<Offset> _lift = Tween(begin: const Offset(0, .012), end: Offset.zero).animate(_fade);

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _alerts = _pulse.fresh.listen(_alert);
      _pulse.start();
      final session = SessionScope.read(context);
      final minutes = int.tryParse('${session.config['background_minutes'] ?? ''}') ?? 15;
      Alerts.enable(session.api, minutes: minutes).then((_) {
        Push.start(session.api, serverOn: session.config['push'] == true);
        _maybeOfferUnlock();
      });
      Alerts.tapped.addListener(_tapped);
      _tapped();
      session.addListener(_waitingNotice);
      _waitingNotice();
    });
  }

  /// Members waiting for approval see the notice once each time the app opens.
  static bool _noticeShown = false;

  static bool _tourShown = false;

  void _waitingNotice() {
    if (!mounted) return;
    final user = SessionScope.read(context).user;
    final approval = (user['approval'] as Map?)?.cast<String, dynamic>();
    final tour = (user['tour'] as Map?)?.cast<String, dynamic>();
    if (!_tourShown && approval?['approved'] != false && tour != null) {
      final has = ((tour['first'] as List?)?.isNotEmpty ?? false) || tour['news'] != null;
      if (has) {
        _tourShown = true;
        showTour(context, tour);
        return;
      }
    }
    if (_noticeShown) return;
    if (approval == null || approval['approved'] != false) return;
    _noticeShown = true;
    showWaitingNotice(context, approval);
  }

  @override
  void dispose() {
    for (final t in _again) {
      t.dispose();
    }
    Alerts.tapped.removeListener(_tapped);
    SessionScope.read(context).removeListener(_waitingNotice);
    _alerts?.cancel();
    _bannerTimer?.cancel();
    _banner?.remove();
    _pulse.dispose();
    _switch.dispose();
    super.dispose();
  }

  /// A notification tapped in the phone's notification bar.
  void _tapped() {
    final note = Alerts.tapped.value;
    if (note == null || !mounted) return;
    Alerts.tapped.value = null;
    openNote(context, note, _select);
  }

  /// A new notification slides in at the top for a few seconds.
  void _alert(Map<String, dynamic> note) {
    if (!mounted) return;
    _bannerTimer?.cancel();
    _banner?.remove();
    final overlay = Overlay.of(context);
    late final OverlayEntry entry;
    entry = OverlayEntry(
      builder: (_) => AlertBanner(
        note: note,
        onTap: () {
          entry.remove();
          if (_banner == entry) _banner = null;
          openNote(context, note, _select);
        },
        onClose: () {
          entry.remove();
          if (_banner == entry) _banner = null;
        },
      ),
    );
    _banner = entry;
    overlay.insert(entry);
    HapticFeedback.lightImpact();
    _bannerTimer = Timer(const Duration(seconds: 6), () {
      if (_banner == entry) {
        entry.remove();
        _banner = null;
      }
    });
  }

  Future<void> _maybeOfferUnlock() async {
    final session = SessionScope.read(context);
    if (!session.offerUnlock || !mounted) return;
    final bio = await session.biometrics.available();
    if (!mounted) return;
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: Colors.white.withValues(alpha: .94),
        title: const Text('Open the app faster'),
        content: Text(
          bio
              ? 'Use your fingerprint or face to open Alumni Connect next time.'
              : 'Set a 4 digit PIN to open Alumni Connect next time, instead of typing your password.',
        ),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Not now')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: Text(bio ? 'Turn on' : 'Set PIN')),
        ],
      ),
    );
    if (!mounted) return;
    if (bio) {
      await session.answerUnlockOffer(yes ?? false);
      if (mounted && session.unlockOn) toast(context, 'Fingerprint or face unlock is on.');
      return;
    }
    if (yes == true) {
      final set = await Navigator.of(context).push<bool>(GlassRoute(builder: (_) => const SecureView(child: PinSetupScreen())));
      if (!mounted) return;
      if (set == true) {
        toast(context, 'Your PIN is set.');
        return;
      }
    }
    await session.declineUnlockOffer();
  }

  /// Tapping the tab you are on scrolls its list to the top and refreshes.
  final List<TabTap> _again = List.generate(navTabs.length, (_) => TabTap());

  void _select(int i) {
    if (i == _index) {
      HapticFeedback.selectionClick();
      _again[i].fire();
      return;
    }
    HapticFeedback.selectionClick();
    setState(() {
      _index = i;
      _visited.add(i);
    });
    _switch.forward(from: 0);
  }

  Widget _page(int i) {
    switch (i) {
      case 0:
        return FeedTab(onOpenTab: _select);
      case 1:
        return const EventsTab();
      case 2:
        return const NetworkTab();
      case 3:
        return const CareersTab();
      case 4:
        return MoreTab(onOpenTab: _select);
      default:
        return const SizedBox.shrink();
    }
  }

  /// Tabs keep their place once opened. The new tab fades in with a slight
  /// lift; nothing else moves, so switching stays light and quick.
  Widget _pages() {
    return Stack(
      children: [
        for (var i = 0; i < navTabs.length; i++)
          if (_visited.contains(i))
            Offstage(
              offstage: i != _index,
              child: TickerMode(
                enabled: i == _index,
                child: FadeTransition(
                  opacity: i == _index ? _fade : kAlwaysCompleteAnimation,
                  child: SlideTransition(
                    position: i == _index ? _lift : const AlwaysStoppedAnimation(Offset.zero),
                    child: KeyedSubtree(
                      key: _keys[i],
                      child: TabSignal(signal: _again[i], child: _page(i)),
                    ),
                  ),
                ),
              ),
            ),
      ],
    );
  }

  @override
  Widget build(BuildContext context) {
    // Back (button or swipe) on any tab other than Home goes to Home first.
    // Only Back on Home leaves the app. Screens opened on top of a tab
    // still close one at a time as before.
    return PopScope(
      canPop: _index == 0,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop && _index != 0) _select(0);
      },
      child: PulseScope(pulse: _pulse, child: _frame(context)),
    );
  }

  Widget _frame(BuildContext context) {
    if (Layout.useRail(context)) {
      return Stack(
        children: [
          const Positioned.fill(child: GlassBackdrop()),
          Scaffold(
            backgroundColor: Colors.transparent,
            body: SafeArea(
              right: false,
              child: Row(
                children: [
                  Padding(
                    padding: const EdgeInsets.fromLTRB(10, 10, 0, 10),
                    child: GlassRail(index: _index, onSelect: _select),
                  ),
                  Expanded(child: _pages()),
                ],
              ),
            ),
          ),
        ],
      );
    }
    return Stack(
      children: [
        const Positioned.fill(child: GlassBackdrop()),
        Scaffold(
          backgroundColor: Colors.transparent,
          extendBody: true,
          body: _pages(),
          bottomNavigationBar: SafeArea(
            minimum: const EdgeInsets.fromLTRB(14, 0, 14, 12),
            child: GlassNavBar(index: _index, onSelect: _select),
          ),
        ),
      ],
    );
  }
}

// ─────────────────────────────────────────────────────────────
// BOTTOM BAR
// A floating glass capsule with equal slots. The maroon pill moves like a
// drop of ink: its front edge sets off first and stretches toward the next
// tab, the back edge follows, and it settles into a round pill again.
// ─────────────────────────────────────────────────────────────
const _glide = Duration(milliseconds: 760);

class GlassNavBar extends StatefulWidget {
  const GlassNavBar({super.key, required this.index, required this.onSelect});

  final int index;
  final ValueChanged<int> onSelect;

  @override
  State<GlassNavBar> createState() => _GlassNavBarState();
}

class _GlassNavBarState extends State<GlassNavBar> with SingleTickerProviderStateMixin {
  late final AnimationController _move = AnimationController(vsync: this, duration: _glide, value: 1);
  late double _from = widget.index.toDouble();
  late double _to = widget.index.toDouble();

  @override
  void didUpdateWidget(GlassNavBar old) {
    super.didUpdateWidget(old);
    if (old.index != widget.index) {
      // Start from wherever the pill is now, even mid move.
      final now = _edges(1).$1;
      _from = now;
      _to = widget.index.toDouble();
      _move.forward(from: 0);
    }
  }

  @override
  void dispose() {
    _move.dispose();
    super.dispose();
  }

  /// The left and right edges of the pill, in slots, at this moment.
  (double, double) _edges(double width) {
    final t = _move.value;
    final right = _to >= _from;
    final lead = Curves.easeInOutCubic.transform((t / .8).clamp(0, 1).toDouble());
    final tail = Curves.easeInOutCubic.transform(((t - .2) / .8).clamp(0, 1).toDouble());
    final a = _from + (_to - _from) * (right ? tail : lead);
    final b = _from + (_to - _from) * (right ? lead : tail);
    return (a, b + width);
  }

  @override
  Widget build(BuildContext context) {
    return Glass(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 7),
      radius: 28,
      tint: .5,
      child: SizedBox(
        height: 50,
        child: LayoutBuilder(
          builder: (context, box) {
            final slot = box.maxWidth / navTabs.length;
            final pillW = (slot - 10).clamp(34.0, 52.0);
            final inset = (slot - pillW) / 2;
            return Stack(
              children: [
                AnimatedBuilder(
                  animation: _move,
                  builder: (context, _) {
                    final (a, b) = _edges(pillW / slot);
                    final left = a * slot + inset;
                    final width = (b - a) * slot;
                    // The pill thins a little while it stretches, like a drop,
                    // and grows a touch when it settles on Network in the middle.
                    final stretch = ((width - pillW) / slot).clamp(0, 1).toDouble();
                    final centre = (a + b - pillW / slot) / 2;
                    final near = (1 - (centre - centreTab).abs()).clamp(0, 1).toDouble();
                    final grow = 6 * near;
                    final height = 30 + 4 * near - 4 * stretch;
                    return Positioned(left: left - grow / 2, top: 1 + (30 - height) / 2, width: width + grow, height: height, child: const _Pill());
                  },
                ),
                Row(
                  children: [
                    for (var i = 0; i < navTabs.length; i++)
                      Expanded(
                        child: _NavItem(tab: navTabs[i], selected: i == widget.index, big: i == centreTab, onTap: () => widget.onSelect(i)),
                      ),
                  ],
                ),
              ],
            );
          },
        ),
      ),
    );
  }
}

class _Pill extends StatelessWidget {
  const _Pill();

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(20),
        gradient: const LinearGradient(colors: [Color(0xFF8E1F33), Brand.maroon, Brand.deep], begin: Alignment.topLeft, end: Alignment.bottomRight),
        boxShadow: [BoxShadow(color: Brand.maroon.withValues(alpha: .3), blurRadius: 12, offset: const Offset(0, 4))],
        border: Border.all(color: Colors.white.withValues(alpha: .18)),
      ),
    );
  }
}

class _NavItem extends StatelessWidget {
  const _NavItem({required this.tab, required this.selected, required this.onTap, this.big = false});

  final NavTab tab;
  final bool selected;
  final VoidCallback onTap;
  final bool big;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      selected: selected,
      label: tab.label,
      child: GestureDetector(
        behavior: HitTestBehavior.opaque,
        onTap: onTap,
        child: TweenAnimationBuilder<double>(
          tween: Tween(end: selected ? 1 : 0),
          duration: const Duration(milliseconds: 520),
          curve: Curves.easeInOutCubic,
          builder: (context, t, _) => Column(
            mainAxisAlignment: MainAxisAlignment.start,
            children: [
              SizedBox(
                height: 32,
                child: Center(
                  child: big && t < 1
                      ? Container(
                          // A faint ring marks Network as the main tab when it is not open.
                          width: 34,
                          height: 34,
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            color: Brand.maroon.withValues(alpha: .07 * (1 - t)),
                            border: Border.all(color: Brand.maroon.withValues(alpha: .18 * (1 - t))),
                          ),
                          child: Icon(selected ? tab.selected : tab.icon, size: 24, color: Color.lerp(Brand.maroon, Colors.white, t)),
                        )
                      : Icon(selected ? tab.selected : tab.icon, size: big ? 24 : 20, color: Color.lerp(Brand.muted, Colors.white, t)),
                ),
              ),
              const SizedBox(height: 2),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 1),
                child: FittedBox(
                  fit: BoxFit.scaleDown,
                  child: Text(
                    tab.label,
                    maxLines: 1,
                    style: TextStyle(
                      fontSize: big ? 11 : 10.5,
                      height: 1.2,
                      fontWeight: selected || big ? FontWeight.w700 : FontWeight.w500,
                      color: Color.lerp(Brand.muted, Brand.maroon, t),
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────
// SIDE RAIL for tablets and short landscape windows
// ─────────────────────────────────────────────────────────────
class GlassRail extends StatelessWidget {
  const GlassRail({super.key, required this.index, required this.onSelect});

  final int index;
  final ValueChanged<int> onSelect;

  @override
  Widget build(BuildContext context) {
    final tall = MediaQuery.sizeOf(context).height >= 480;
    final item = tall ? 64.0 : 50.0;
    return Glass(
      padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 10),
      radius: 26,
      tint: .46,
      child: SizedBox(
        width: 70,
        child: Column(
          children: [
            if (tall) ...[const BrandMark(size: 18, showName: false), const SizedBox(height: 14)],
            SizedBox(
              height: item * navTabs.length,
              child: Stack(
                children: [
                  AnimatedPositioned(
                    duration: _glide,
                    curve: Curves.easeInOutCubic,
                    top: index * item + 4,
                    left: 4,
                    right: 4,
                    height: item - 8,
                    child: DecoratedBox(
                      decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(18),
                        gradient: const LinearGradient(
                          colors: [Color(0xFF861A2C), Brand.maroon, Brand.deep],
                          begin: Alignment.topLeft,
                          end: Alignment.bottomRight,
                        ),
                        boxShadow: [BoxShadow(color: Brand.maroon.withValues(alpha: .35), blurRadius: 14, offset: const Offset(0, 5))],
                      ),
                    ),
                  ),
                  for (var i = 0; i < navTabs.length; i++)
                    Positioned(
                      top: i * item,
                      left: 0,
                      right: 0,
                      height: item,
                      child: GestureDetector(
                        behavior: HitTestBehavior.opaque,
                        onTap: () => onSelect(i),
                        child: Column(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            Icon(i == index ? navTabs[i].selected : navTabs[i].icon, size: 20, color: i == index ? Colors.white : Brand.muted),
                            if (tall) ...[
                              const SizedBox(height: 3),
                              Text(
                                navTabs[i].label,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: TextStyle(
                                  fontSize: 10.5,
                                  fontWeight: i == index ? FontWeight.w700 : FontWeight.w500,
                                  color: i == index ? Colors.white : Brand.muted,
                                ),
                              ),
                            ],
                          ],
                        ),
                      ),
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// The glass alert for a new notification while the app is open.
class AlertBanner extends StatefulWidget {
  const AlertBanner({super.key, required this.note, required this.onTap, required this.onClose});

  final Map<String, dynamic> note;
  final VoidCallback onTap;
  final VoidCallback onClose;

  @override
  State<AlertBanner> createState() => _AlertBannerState();
}

class _AlertBannerState extends State<AlertBanner> with SingleTickerProviderStateMixin {
  late final AnimationController _in = AnimationController(vsync: this, duration: const Duration(milliseconds: 420))..forward();

  @override
  void dispose() {
    _in.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final actor = (widget.note['actor'] as Map?)?.cast<String, dynamic>();
    final curve = CurvedAnimation(parent: _in, curve: Curves.easeOutBack);
    return Positioned(
      left: 12,
      right: 12,
      top: MediaQuery.paddingOf(context).top + 8,
      child: SlideTransition(
        position: Tween(begin: const Offset(0, -1.4), end: Offset.zero).animate(curve),
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 560),
            child: Material(
              type: MaterialType.transparency,
              child: Dismissible(
                key: ValueKey(widget.note['id']),
                direction: DismissDirection.up,
                onDismissed: (_) => widget.onClose(),
                child: GestureDetector(
                  onTap: widget.onTap,
                  child: Glass(
                    tint: .9,
                    radius: 20,
                    padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
                    child: Row(
                      children: [
                        if (actor != null)
                          Avatar(photo: '${actor['photo'] ?? ''}', initials: '${actor['initials'] ?? ''}', size: 36)
                        else
                          const Icon(Icons.notifications_rounded, color: Brand.maroon),
                        const SizedBox(width: 10),
                        Expanded(
                          child: Text(
                            '${widget.note['text'] ?? ''}',
                            maxLines: 2,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(fontSize: 13.5, fontWeight: FontWeight.w600),
                          ),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
