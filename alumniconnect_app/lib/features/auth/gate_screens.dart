import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/config.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import 'pin_screens.dart';

/// Looks exactly like the system splash (the same maroon and the same mark
/// in the same place), so the two read as one screen while the app checks
/// the stored sign in.
class StartingScreen extends StatelessWidget {
  const StartingScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: SystemUiOverlayStyle.light,
      child: const SizedBox.expand(
        child: ColoredBox(
          color: Brand.maroon,
          child: Center(child: Image(image: AssetImage('assets/images/logo_light.png'), width: 143, height: 143)),
        ),
      ),
    );
  }
}

class OfflineScreen extends StatelessWidget {
  const OfflineScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final session = SessionScope.read(context);
    return GlassScaffold(
      showBar: false,
      body: FormColumn(
        top: const Center(child: BrandMark(size: 22)),
        children: [
          const Icon(Icons.wifi_off_rounded, color: Brand.brass, size: 30),
          const SizedBox(height: 10),
          Text('No connection', textAlign: TextAlign.center, style: Theme.of(context).textTheme.headlineSmall),
          const SizedBox(height: 6),
          Text(
            'Check your internet connection and try again.',
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.bodyMedium?.copyWith(color: Brand.muted),
          ),
          const SizedBox(height: 20),
          BusyButton(label: 'Try again', onPressed: session.retry),
        ],
      ),
    );
  }
}

/// An app older than the lowest version set in management must update.
class UpdateScreen extends StatelessWidget {
  const UpdateScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final session = SessionScope.read(context);
    final link = storeLink(session.config);
    return GlassScaffold(
      showBar: false,
      body: FormColumn(
        top: const Center(child: BrandMark(size: 22)),
        children: [
          const Icon(Icons.system_update_rounded, color: Brand.brass, size: 30),
          const SizedBox(height: 10),
          Text('Time to update', textAlign: TextAlign.center, style: Theme.of(context).textTheme.headlineSmall),
          const SizedBox(height: 6),
          Text(
            'This version of Alumni Connect is no longer supported. Update the app to keep using it.',
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.bodyMedium?.copyWith(color: Brand.muted),
          ),
          const SizedBox(height: 20),
          if (link.isNotEmpty)
            BusyButton(
              label: AppConfig.platform == 'ios' ? 'Open the App Store' : 'Open Google Play',
              onPressed: () async {
                await launchUrl(Uri.parse(link), mode: LaunchMode.externalApplication);
              },
            ),
        ],
      ),
    );
  }
}

/// Shown when the phone or this copy of the app cannot be trusted. The
/// session is already closed on this phone.
class BlockedScreen extends StatelessWidget {
  const BlockedScreen({super.key, required this.reason});

  final String reason;

  @override
  Widget build(BuildContext context) {
    final session = SessionScope.read(context);
    final link = storeLink(session.config);
    return GlassScaffold(
      showBar: false,
      body: FormColumn(
        top: const Center(child: BrandMark(size: 22)),
        children: [
          const Icon(Icons.gpp_bad_outlined, color: Brand.red, size: 32),
          const SizedBox(height: 10),
          Text('Alumni Connect cannot open', textAlign: TextAlign.center, style: Theme.of(context).textTheme.headlineSmall),
          const SizedBox(height: 6),
          Text(
            reason,
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.bodyMedium?.copyWith(color: Brand.muted),
          ),
          const SizedBox(height: 6),
          Text(
            'To keep your account safe, use the app from the App Store or Google Play on a phone that has not been changed.',
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.bodySmall,
          ),
          const SizedBox(height: 20),
          if (link.isNotEmpty)
            BusyButton(
              label: AppConfig.platform == 'ios' ? 'Open the App Store' : 'Open Google Play',
              onPressed: () async {
                await launchUrl(Uri.parse(link), mode: LaunchMode.externalApplication);
              },
            ),
        ],
      ),
    );
  }
}

/// Fingerprint or face unlock after the app was away for a while.
class LockScreen extends StatefulWidget {
  const LockScreen({super.key});

  @override
  State<LockScreen> createState() => _LockScreenState();
}

class _LockScreenState extends State<LockScreen> {
  bool _failed = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!SessionScope.read(context).pinOn) _unlock();
    });
  }

  Future<void> _unlock() async {
    final ok = await SessionScope.read(context).unlock();
    if (!ok && mounted) setState(() => _failed = true);
  }

  Future<String?> _pin(String pin) async {
    final left = await SessionScope.read(context).unlockWithPin(pin);
    if (left == Session.pinTries || left == 0) return null;
    return left == 1 ? 'Wrong PIN. One try left before you sign in with your password.' : 'Wrong PIN. $left tries left.';
  }

  @override
  Widget build(BuildContext context) {
    final session = SessionScope.of(context);
    final text = Theme.of(context).textTheme;
    return GlassScaffold(
      showBar: false,
      body: FormColumn(
        top: const Center(child: BrandMark(size: 22)),
        children: [
          Center(
            child: Avatar(photo: '${session.user['photo'] ?? ''}', initials: '${session.user['initials'] ?? ''}', size: 64),
          ),
          const SizedBox(height: 12),
          Text(session.firstName.isEmpty ? 'Welcome back' : 'Welcome back, ${session.firstName}', textAlign: TextAlign.center, style: text.headlineSmall),
          const SizedBox(height: 14),
          if (session.pinOn)
            PinPad(title: 'Enter your PIN', onDone: _pin)
          else ...[
            Text(
              _failed ? 'That did not work. Try again.' : 'Use your fingerprint or face to open the app.',
              textAlign: TextAlign.center,
              style: text.bodyMedium?.copyWith(color: _failed ? Brand.red : Brand.muted),
            ),
            const SizedBox(height: 20),
            BusyButton(label: 'Unlock', icon: Icons.fingerprint_rounded, onPressed: _unlock),
          ],
          const SizedBox(height: 6),
          TextButton(onPressed: () => session.signOut(), child: const Text('Sign in with a password instead')),
        ],
      ),
    );
  }
}

/// Where to get the newest app: the App Store on iPhone; on Android, Google
/// Play, then AppGallery, then the APK download, whichever is set.
String storeLink(Map<String, dynamic> config) {
  final keys = AppConfig.platform == 'ios' ? ['appstore_link'] : ['play_link', 'appgallery_link', 'apk_link'];
  for (final k in keys) {
    final v = '${config[k] ?? ''}';
    if (v.isNotEmpty) return v;
  }
  return '';
}
