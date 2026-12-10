import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';
import 'package:google_sign_in/google_sign_in.dart';

import '../../core/api.dart';
import '../../core/config.dart';
import '../../core/forms.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import 'forgot_screen.dart';
import 'join_screen.dart';

enum _Way { password, code }

/// Sign in with a password, or with a 6 digit code sent to the email.
/// A password sign in never sends a code.
class SignInScreen extends StatefulWidget {
  const SignInScreen({super.key});

  @override
  State<SignInScreen> createState() => _SignInScreenState();
}

class _SignInScreenState extends State<SignInScreen> {
  final _identifier = TextEditingController();
  final _password = TextEditingController();
  final _code = TextEditingController();
  _Way _way = _Way.password;
  bool _codeSent = false;
  String? _error;
  String? _note;

  @override
  void dispose() {
    _identifier.dispose();
    _password.dispose();
    _code.dispose();
    super.dispose();
  }

  Session get _session => SessionScope.read(context);

  Future<void> _signIn() async {
    final id = _identifier.text.trim();
    if (id.isEmpty || _password.text.isEmpty) {
      setState(() => _error = 'Enter your email and your password.');
      return;
    }
    final session = _session;
    await _run(() async {
      final data = await session.api.post('/auth/signin/', auth: false, body: {'identifier': id, 'password': _password.text, ...await session.deviceFields()});
      TextInput.finishAutofillContext();
      await session.accept(data);
    });
  }

  Future<void> _sendCode() async {
    final id = _identifier.text.trim();
    if (id.isEmpty) {
      setState(() => _error = 'Enter your email.');
      return;
    }
    final session = _session;
    await _run(() async {
      final data = await session.api.post('/auth/code/send/', auth: false, body: {'identifier': id});
      if (!mounted) return;
      setState(() {
        _codeSent = true;
        _note = '${data['message'] ?? 'Check your email for the code.'}';
      });
    });
  }

  Future<void> _checkCode() async {
    final code = _code.text.trim();
    if (!RegExp(r'^\d{6}$').hasMatch(code)) {
      setState(() => _error = 'Enter the 6 digit code.');
      return;
    }
    final session = _session;
    await _run(() async {
      final data = await session.api.post(
        '/auth/code/verify/',
        auth: false,
        body: {'identifier': _identifier.text.trim(), 'code': code, ...await session.deviceFields()},
      );
      await session.accept(data);
    });
  }

  /// Shown only when the build has a Google client ID for this platform and the server has Google sign in set up.
  bool get _googleOn {
    if (AppConfig.googleServerClientId.isEmpty || _session.config['google'] != true) return false;
    return AppConfig.platform != 'ios' || AppConfig.googleIosClientId.isNotEmpty;
  }

  Future<void> _google() async {
    final session = _session;
    await _run(() async {
      final google = GoogleSignIn.instance;
      try {
        if (!_googleReady) {
          await google.initialize(clientId: AppConfig.platform == 'ios' ? AppConfig.googleIosClientId : null, serverClientId: AppConfig.googleServerClientId);
          _googleReady = true;
        }
        final account = await google.authenticate();
        final token = account.authentication.idToken;
        await google.signOut();
        if (token == null || token.isEmpty) {
          if (mounted) setState(() => _error = 'Google did not confirm the sign in. Please try again.');
          return;
        }
        final data = await session.api.post('/auth/google/', auth: false, body: {'id_token': token, ...await session.deviceFields()});
        await session.accept(data);
      } on ApiError {
        rethrow;
      } catch (_) {
        // Closing the Google window is not an error worth showing.
      }
    });
  }

  static bool _googleReady = false;

  Future<void> _run(Future<void> Function() work) async {
    setState(() => _error = null);
    try {
      await work();
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _forgot() async {
    final done = await Navigator.of(context).push<String>(GlassRoute(builder: (_) => ForgotScreen(identifier: _identifier.text.trim())));
    if (done != null && mounted) {
      setState(() {
        _error = null;
        _note = done;
        _password.clear();
      });
    }
  }

  void _switch(_Way way) {
    setState(() {
      _way = way;
      _error = null;
      _note = null;
      _codeSent = false;
      _code.clear();
    });
  }

  @override
  Widget build(BuildContext context) {
    final session = SessionScope.of(context);
    final text = Theme.of(context).textTheme;
    final notice = session.notice;
    return AuthLayout(
      child: AutofillGroup(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text('Sign in', style: text.headlineSmall),
            const SizedBox(height: 16),
            SegmentedButton<_Way>(
              showSelectedIcon: false,
              style: SegmentedButton.styleFrom(
                selectedBackgroundColor: Brand.maroon,
                selectedForegroundColor: Colors.white,
                foregroundColor: Brand.ink,
                backgroundColor: Colors.white,
                side: const BorderSide(color: Brand.line),
                textStyle: const TextStyle(fontFamily: 'Bricolage', fontWeight: FontWeight.w600, fontSize: 13.5),
              ),
              segments: const [
                ButtonSegment(value: _Way.password, label: Text('Password')),
                ButtonSegment(value: _Way.code, label: Text('Email code')),
              ],
              selected: {_way},
              onSelectionChanged: (s) => _switch(s.first),
            ),
            const SizedBox(height: 18),
            if (_error != null) ...[
              Notice(_error!),
              const SizedBox(height: 14),
            ] else if (_note != null) ...[
              Notice(_note!, good: true),
              const SizedBox(height: 14),
            ] else if (notice != null) ...[
              Notice(notice, error: false),
              const SizedBox(height: 14),
            ],
            AppField(
              controller: _identifier,
              label: 'Email',
              keyboard: TextInputType.emailAddress,
              autofill: const [AutofillHints.email],
              maxLength: 254,
              action: _way == _Way.password ? TextInputAction.next : TextInputAction.done,
              onSubmitted: _way == _Way.code && !_codeSent ? (_) => _sendCode() : null,
            ),
            const SizedBox(height: 12),
            if (_way == _Way.password) ...[
              AppField(
                controller: _password,
                label: 'Password',
                password: true,
                autofill: const [AutofillHints.password],
                action: TextInputAction.done,
                onSubmitted: (_) => _signIn(),
              ),
              Align(
                alignment: Alignment.centerRight,
                child: TextButton(onPressed: _forgot, child: const Text('Forgot password?')),
              ),
              const SizedBox(height: 4),
              BusyButton(label: 'Sign in', onPressed: _signIn),
            ] else if (!_codeSent) ...[
              const SizedBox(height: 4),
              BusyButton(label: 'Send me a code', onPressed: _sendCode),
            ] else ...[
              AppField(
                controller: _code,
                label: '6 digit code',
                keyboard: TextInputType.number,
                autofill: const [AutofillHints.oneTimeCode],
                formatters: [FilteringTextInputFormatter.digitsOnly],
                maxLength: 6,
                action: TextInputAction.done,
                autofocus: true,
                onSubmitted: (_) => _checkCode(),
              ),
              PasteCodeButton(controller: _code, onPasted: _checkCode),
              const SizedBox(height: 16),
              BusyButton(label: 'Sign in', onPressed: _checkCode),
              TextButton(onPressed: _sendCode, child: const Text('Send a new code')),
            ],
            if (_googleOn) ...[
              const SizedBox(height: 14),
              Row(
                children: [
                  const Expanded(child: Divider()),
                  Padding(
                    padding: const EdgeInsets.symmetric(horizontal: 10),
                    child: Text('or', style: text.bodySmall?.copyWith(color: Brand.muted)),
                  ),
                  const Expanded(child: Divider()),
                ],
              ),
              const SizedBox(height: 12),
              OutlinedButton.icon(
                onPressed: _google,
                icon: const Icon(Icons.account_circle_outlined, size: 20),
                label: const Text('Continue with Google'),
                style: OutlinedButton.styleFrom(
                  foregroundColor: Brand.ink,
                  backgroundColor: Colors.white,
                  side: const BorderSide(color: Brand.line),
                  minimumSize: const Size.fromHeight(48),
                  shape: const StadiumBorder(),
                ),
              ),
            ],
            const SizedBox(height: 26),
            if (session.joiningOpen)
              Wrap(
                alignment: WrapAlignment.center,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  Text('New to Alumni Connect?', style: text.bodyMedium?.copyWith(color: Brand.muted)),
                  TextButton(
                    onPressed: () => Navigator.of(context).push(GlassRoute(builder: (_) => const JoinScreen())),
                    child: const Text('Join'),
                  ),
                ],
              ),
          ],
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────
// SIGN IN LAYOUT
// As on the website: a large photo of graduates under a maroon shade with
// the welcome, and the form on frosted glass. Side by side on wide screens.
// ─────────────────────────────────────────────────────────────
class AuthLayout extends StatelessWidget {
  const AuthLayout({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context) {
    final size = MediaQuery.sizeOf(context);
    final wide = size.width >= 840 || (size.width > size.height && size.width >= 640);
    final form = Glass(
      radius: 28,
      tint: .62,
      padding: EdgeInsets.symmetric(horizontal: size.width < 360 ? 16 : 22, vertical: 22),
      child: child,
    );
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: SystemUiOverlayStyle.light,
      child: Stack(
        children: [
          const Positioned.fill(child: GlassBackdrop()),
          Scaffold(
            backgroundColor: Colors.transparent,
            body: wide
                ? Row(
                    children: [
                      const Expanded(
                        child: Padding(padding: EdgeInsets.all(14), child: _Hero(tall: true)),
                      ),
                      Expanded(
                        child: SafeArea(
                          child: Center(
                            child: SingleChildScrollView(
                              padding: const EdgeInsets.all(24),
                              child: ConstrainedBox(
                                constraints: const BoxConstraints(maxWidth: 440),
                                child: Reveal(child: form),
                              ),
                            ),
                          ),
                        ),
                      ),
                    ],
                  )
                : SingleChildScrollView(
                    keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
                    padding: EdgeInsets.only(bottom: MediaQuery.paddingOf(context).bottom + 24),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Padding(
                          padding: EdgeInsets.fromLTRB(10, MediaQuery.paddingOf(context).top + 6, 10, 0),
                          child: SizedBox(height: (size.height * .44).clamp(280.0, 400.0), child: const _Hero()),
                        ),
                        Transform.translate(
                          offset: const Offset(0, -34),
                          child: Padding(
                            padding: Layout.page(context, top: 0, bottom: 0, max: 480),
                            child: Reveal(delay: const Duration(milliseconds: 220), offset: 34, child: form),
                          ),
                        ),
                      ],
                    ),
                  ),
          ),
        ],
      ),
    );
  }
}

class _Hero extends StatefulWidget {
  const _Hero({this.tall = false});

  final bool tall;

  @override
  State<_Hero> createState() => _HeroState();
}

class _HeroState extends State<_Hero> with TickerProviderStateMixin {
  // The photo settles in, then keeps a very slow drift so the page feels alive.
  late final AnimationController _c = AnimationController(vsync: this, duration: const Duration(seconds: 18))..repeat(reverse: true);
  late final AnimationController _settle = AnimationController(vsync: this, duration: const Duration(milliseconds: 1600))..forward();

  @override
  void dispose() {
    _c.dispose();
    _settle.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final big = widget.tall;
    return ClipRRect(
      borderRadius: BorderRadius.circular(30),
      child: DecoratedBox(
        decoration: const BoxDecoration(color: Brand.deep),
        child: Stack(
          fit: StackFit.expand,
          children: [
            AnimatedBuilder(
              animation: Listenable.merge([_c, _settle]),
              builder: (context, child) {
                final settle = Curves.easeOutCubic.transform(_settle.value);
                final drift = Curves.easeInOut.transform(_c.value);
                return Transform.scale(scale: 1.16 - .1 * settle + .04 * drift, alignment: Alignment(-.2 + .4 * drift, -.3), child: child);
              },
              child: Image.asset('assets/images/hero.jpg', fit: BoxFit.cover, alignment: const Alignment(0, -.4)),
            ),
            const DecoratedBox(
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [Color(0x8C26060C), Color(0x1A3D0A14), Color(0xE626060C)],
                  stops: [0, .4, 1],
                ),
              ),
            ),
            Positioned(
              left: 16,
              top: 16,
              child: Reveal(
                delay: const Duration(milliseconds: 150),
                child: Glass(
                  dark: true,
                  shadow: false,
                  radius: 30,
                  padding: const EdgeInsets.fromLTRB(8, 6, 14, 6),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Image.asset('assets/images/logo_light.png', width: 28, height: 28),
                      const SizedBox(width: 6),
                      const Text.rich(
                        TextSpan(
                          children: [
                            TextSpan(text: 'Alumni '),
                            TextSpan(
                              text: 'Connect',
                              style: TextStyle(color: Brand.gold),
                            ),
                          ],
                        ),
                        style: TextStyle(fontFamily: 'Marcellus', fontSize: 17, color: Colors.white),
                      ),
                    ],
                  ),
                ),
              ),
            ),
            Positioned(
              left: 20,
              right: 20,
              bottom: big ? 40 : 52,
              child: Reveal(
                delay: const Duration(milliseconds: 320),
                offset: 24,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text.rich(
                      const TextSpan(
                        children: [
                          TextSpan(text: 'WELCOME\n'),
                          TextSpan(
                            text: 'BACK HOME',
                            style: TextStyle(color: Brand.gold),
                          ),
                        ],
                      ),
                      style: TextStyle(fontFamily: 'Marcellus', fontSize: big ? 52 : 36, height: 1.02, color: Colors.white),
                    ),
                    const SizedBox(height: 8),
                    Text('Your classmates, events and jobs are one step away.', style: TextStyle(color: Colors.white.withValues(alpha: .85), fontSize: 14.5)),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
