import 'package:material_ui/material_ui.dart';

import 'core/layout.dart';
import 'core/shield.dart';
import 'core/session.dart';
import 'core/theme.dart';
import 'features/auth/gate_screens.dart';
import 'features/auth/signin_screen.dart';
import 'features/shell/shell.dart';

final navigatorKey = GlobalKey<NavigatorState>();

class AlumniApp extends StatelessWidget {
  const AlumniApp({super.key, required this.session});

  final Session session;

  @override
  Widget build(BuildContext context) {
    return SessionScope(
      session: session,
      child: MaterialApp(
        title: 'Alumni Connect',
        debugShowCheckedModeBanner: false,
        navigatorKey: navigatorKey,
        theme: AppTheme.light(),
        themeMode: ThemeMode.light,
        builder: (context, child) => MediaQuery(
          data: MediaQuery.of(context).copyWith(textScaler: Layout.clampText(context)),
          child: child ?? const SizedBox.shrink(),
        ),
        home: ValueListenableBuilder<String?>(
          valueListenable: Shield.blocked,
          builder: (context, reason, gate) => reason == null ? gate! : BlockedScreen(reason: reason),
          child: const _Gate(),
        ),
      ),
    );
  }
}

/// Shows the right first screen for the session, and clears any open
/// sign in or join pages once the person is signed in or out.
class _Gate extends StatefulWidget {
  const _Gate();

  @override
  State<_Gate> createState() => _GateState();
}

class _GateState extends State<_Gate> {
  Stage? _last;

  @override
  Widget build(BuildContext context) {
    final stage = SessionScope.of(context).stage;
    if (_last != null && _last != stage) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        navigatorKey.currentState?.popUntil((route) => route.isFirst);
      });
    }
    _last = stage;
    final Widget screen = switch (stage) {
      Stage.starting => const StartingScreen(),
      Stage.offline => const OfflineScreen(),
      Stage.update => const UpdateScreen(),
      Stage.signedOut => const SecureView(child: SignInScreen()),
      Stage.locked => const SecureView(child: LockScreen()),
      Stage.signedIn => const Shell(),
    };
    return AnimatedSwitcher(
      duration: const Duration(milliseconds: 650),
      switchInCurve: Curves.easeOutCubic,
      switchOutCurve: Curves.easeInCubic,
      layoutBuilder: (current, previous) => Stack(fit: StackFit.expand, children: [...previous, ?current]),
      transitionBuilder: (child, animation) => FadeTransition(
        opacity: animation,
        child: ScaleTransition(scale: Tween(begin: 1.04, end: 1.0).animate(animation), child: child),
      ),
      child: KeyedSubtree(key: ValueKey(stage), child: screen),
    );
  }
}
