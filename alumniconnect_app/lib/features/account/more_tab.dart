import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../auth/pin_screens.dart';
import '../../core/api.dart';
import '../../core/config.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/shield.dart';
import '../../core/tab_signal.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../events/event_screen.dart';
import '../giving/giving_screen.dart';
import '../jobs/jobs_screen.dart';
import '../mentoring/mentoring_tab.dart';
import '../people/safety.dart';
import '../people/edit_profile_screen.dart';
import '../work/eventdesk_screen.dart';
import '../work/hiring_screen.dart';
import '../work/invites_screen.dart';
import '../work/mentorship_screen.dart';
import 'id_card_screen.dart';
import '../people/profile_screen.dart';
import '../approvals/approvals_screen.dart';
import '../saved/saved_screen.dart';
import '../tastes/interests_screen.dart';
import 'account_screens.dart';
import 'me_parts.dart';

/// Me: the member card and numbers, shortcuts, upcoming events, then sign
/// in, security and help.
class MoreTab extends StatefulWidget {
  const MoreTab({super.key, required this.onOpenTab});

  final ValueChanged<int> onOpenTab;

  @override
  State<MoreTab> createState() => _MoreTabState();
}

class _MoreTabState extends State<MoreTab> with TabReselect<MoreTab> {
  final _scroll = ScrollController();
  final _refreshKey = GlobalKey<RefreshIndicatorState>();

  @override
  void onReselect() => toTopAndRefresh(_scroll, _refreshKey);

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  bool? _canUnlock;
  Map<String, dynamic>? _home;

  @override
  void initState() {
    super.initState();
    SessionScope.read(context).biometrics.available().then((v) {
      if (mounted) setState(() => _canUnlock = v);
    });
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    final session = SessionScope.read(context);
    try {
      final data = await session.api.get('/home/');
      if (!mounted) return;
      final me = data['me'];
      if (me is Map<String, dynamic>) await session.updateUser(me);
      if (mounted) setState(() => _home = data);
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  void _push(Widget screen) => Navigator.of(context).push(GlassRoute(builder: (_) => screen));

  Future<void> _editProfile() async {
    final api = SessionScope.read(context).api;
    try {
      final data = await api.get('/me/');
      if (!mounted) return;
      final saved = await Navigator.of(context)
          .push<bool>(GlassRoute(builder: (_) => EditProfileScreen(profile: Map<String, dynamic>.from(data['profile'] as Map))));
      if (saved == true && mounted) await _load();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _toggleUnlock(bool on) async {
    final ok = await SessionScope.read(context).setUnlock(on);
    if (!mounted) return;
    if (!ok) toast(context, 'Fingerprint or face check did not work.');
  }

  Future<void> _togglePin(bool on) async {
    final session = SessionScope.read(context);
    if (!on) {
      await session.turnOffUnlock();
      if (mounted) toast(context, 'PIN turned off.');
      return;
    }
    final set = await Navigator.of(context).push<bool>(GlassRoute(builder: (_) => const SecureView(child: PinSetupScreen())));
    if (set == true && mounted) toast(context, 'Your PIN is set.');
  }

  Future<void> _open(String link) async {
    if (link.isEmpty) return;
    await launchUrl(Uri.parse(link), mode: LaunchMode.externalApplication);
  }

  Future<void> _confirmSignOut({required bool everywhere}) async {
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: Colors.white.withValues(alpha: .95),
        title: Text(everywhere ? 'Sign out everywhere?' : 'Sign out?'),
        content: Text(everywhere ? 'This signs you out on this phone, your other phones and every browser.' : 'You can sign in again any time.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Sign out')),
        ],
      ),
    );
    if (yes == true && mounted) await SessionScope.read(context).signOut(everywhere: everywhere);
  }

  @override
  Widget build(BuildContext context) {
    final session = SessionScope.of(context);
    final user = session.user;
    final config = session.config;
    final text = Theme.of(context).textTheme;
    final email = '${config['email'] ?? ''}';
    final whatsapp = '${config['support_whatsapp'] ?? ''}'.replaceAll(RegExp(r'\D'), '');
    final stats = (_home?['stats'] as Map?)?.cast<String, dynamic>() ?? const <String, dynamic>{};
    final tools = List<String>.from((_home?['tools'] as List?) ?? const []);
    final approval = (SessionScope.of(context).user['approval'] as Map?)?.cast<String, dynamic>() ?? const {};
    final going = List<Map<String, dynamic>>.from((_home?['going'] as List?) ?? const []);
    return SafeArea(
      bottom: false,
      child: RefreshIndicator(
        key: _refreshKey,
        color: Brand.maroon,
        onRefresh: _load,
        child: ListView(
          controller: _scroll,
          padding: Layout.page(context, top: 14, bottom: MediaQuery.paddingOf(context).bottom + 24),
          children: [
            Text('Me', style: text.headlineMedium),
            const SizedBox(height: 16),
            Reveal(
              child: Pressable(
                onTap: () => Navigator.of(context).push(GlassRoute(builder: (_) => const ProfileScreen(id: 'me'))),
                scale: .985,
                child: MeCard(user: user, stats: stats, loading: _home == null),
              ),
            ),
            const SizedBox(height: 16),
            Reveal(
              delay: Reveal.step(1),
              child: ShortcutGrid(
                loading: _home == null,
                items: [
                  Shortcut(Icons.confirmation_number_outlined, 'My events', stats['going'], () => widget.onOpenTab(1)),
                  Shortcut(Icons.work_outline_rounded, 'Jobs', null, () => _push(const JobsScreen())),
                  Shortcut(Icons.bookmark_added_outlined, 'Saved jobs', stats['saved_jobs'], () => _push(const JobsScreen(filter: 'saved'))),
                  Shortcut(Icons.bookmark_border_rounded, 'Saved posts', stats['saved_posts'], () => _push(const SavedScreen())),
                  Shortcut(Icons.star_border_rounded, 'Mentoring', stats['mentoring'], () {
                    careersView.value = 'requests';
                    widget.onOpenTab(3);
                  }),
                  Shortcut(Icons.calendar_month_outlined, 'Invitations', stats['invites'], () => _push(const InvitesScreen())),
                  Shortcut(Icons.school_outlined, 'My class', stats['classmates'], () => widget.onOpenTab(2)),
                  Shortcut(Icons.volunteer_activism_outlined, 'Giving', null, () => _push(const GivingScreen())),
                  if (tools.contains('hiring')) Shortcut(Icons.assignment_outlined, 'Hiring', null, () => _push(const HiringScreen())),
                  if (tools.contains('mentorship')) Shortcut(Icons.person_search_outlined, 'Mentorship', null, () => _push(const MentorshipScreen())),
                  if (tools.contains('eventdesk')) Shortcut(Icons.flag_outlined, 'Event desk', null, () => _push(const EventDeskScreen())),
                  Shortcut(Icons.badge_outlined, 'ID card', null, () => _push(const IdCardScreen())),
                  if (approval['is_rep'] == true)
                    Shortcut(
                      Icons.verified_outlined,
                      'Approve classmates',
                      (approval['waiting'] ?? 0) == 0 ? null : approval['waiting'],
                      () => _push(const ApprovalsScreen()),
                    ),
                ],
              ),
            ),
            const SizedBox(height: 16),
            Reveal(
              delay: Reveal.step(2),
              child: GlassSection(
                title: 'Your events',
                action: 'See events',
                onAction: () => widget.onOpenTab(1),
                child: _home == null
                    ? const RowsSkeleton()
                    : going.isEmpty
                    ? const QuietText('Events you register for will show here.')
                    : Column(
                        children: [
                          for (final e in going)
                            EventRow(
                              event: e,
                              onTap: () => _push(EventScreen(slug: '${e['slug']}')),
                            ),
                        ],
                      ),
              ),
            ),
            const SizedBox(height: 18),
            const _Heading('Profile'),
            Glass(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Column(
                children: [
                  _Row(
                    icon: Icons.person_outline_rounded,
                    title: 'View my profile',
                    onTap: () => Navigator.of(context).push(GlassRoute(builder: (_) => const ProfileScreen(id: 'me'))),
                  ),
                  const Divider(indent: 64),
                  _Row(icon: Icons.edit_outlined, title: 'Edit profile, photo and cover', onTap: _editProfile),
                  const Divider(indent: 64),
                  _Row(
                    icon: Icons.shield_outlined,
                    title: 'Privacy',
                    onTap: () => Navigator.of(context).push(GlassRoute(builder: (_) => const PrivacyScreen())),
                  ),
                  const Divider(indent: 64),
                  _Row(
                    icon: Icons.favorite_border_rounded,
                    title: 'Your interests',
                    onTap: () => Navigator.of(context).push(GlassRoute(builder: (_) => const InterestsScreen())),
                  ),
                  const Divider(indent: 64),
                  _Row(
                    icon: Icons.notifications_none_rounded,
                    title: 'Notifications',
                    onTap: () => Navigator.of(context).push(GlassRoute(builder: (_) => const NotificationSettingsScreen())),
                  ),
                  const Divider(indent: 64),
                  _Row(
                    icon: Icons.block_rounded,
                    title: 'Blocked members',
                    onTap: () => Navigator.of(context).push(GlassRoute(builder: (_) => const BlockedScreen())),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 18),
            const _Heading('Sign in and security'),
            Glass(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Column(
                children: [
                  if (_canUnlock == true) ...[
                    SwitchListTile(
                      value: session.unlockOn && !session.pinOn,
                      onChanged: _toggleUnlock,
                      secondary: const _Icon(Icons.fingerprint_rounded),
                      title: Text('Fingerprint or face unlock', style: text.titleSmall),
                      subtitle: Text('Asked when the app opens and after 5 minutes away.', style: text.bodySmall),
                    ),
                    const Divider(indent: 64),
                  ],
                  SwitchListTile(
                    value: session.pinOn,
                    onChanged: _togglePin,
                    secondary: const _Icon(Icons.pin_outlined),
                    title: Text('Open with a 4 digit PIN', style: text.titleSmall),
                    subtitle: Text('Your password stays the same. Five wrong PINs ask for the password.', style: text.bodySmall),
                  ),
                  if (session.pinOn) ...[const Divider(indent: 64), _Row(icon: Icons.password_rounded, title: 'Change PIN', onTap: () => _togglePin(true))],
                  const Divider(indent: 64),
                  _Row(
                    icon: Icons.lock_outline_rounded,
                    title: 'Change password',
                    onTap: () => Navigator.of(context).push(GlassRoute(builder: (_) => const SecureView(child: ChangePasswordScreen()))),
                  ),
                  const Divider(indent: 64),
                  _Row(icon: Icons.devices_other_rounded, title: 'Sign out everywhere', onTap: () => _confirmSignOut(everywhere: true)),
                  const Divider(indent: 64),
                  _Row(
                    icon: Icons.person_off_outlined,
                    title: 'Close my account',
                    danger: true,
                    onTap: () => Navigator.of(context).push(GlassRoute(builder: (_) => const SecureView(child: CloseAccountScreen()))),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 18),
            const _Heading('Help'),
            Glass(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Column(
                children: [
                  if (whatsapp.isNotEmpty) ...[
                    _Row(icon: Icons.support_agent_rounded, title: 'Chat with us on WhatsApp', onTap: () => _open('https://wa.me/$whatsapp')),
                    const Divider(indent: 64),
                  ],
                  if (email.isNotEmpty) ...[
                    _Row(icon: Icons.mail_outline_rounded, title: 'Email $email', onTap: () => _open('mailto:$email')),
                    const Divider(indent: 64),
                  ],
                  _Row(icon: Icons.description_outlined, title: 'Terms', onTap: () => _open('${config['terms_url'] ?? ''}')),
                  const Divider(indent: 64),
                  _Row(icon: Icons.privacy_tip_outlined, title: 'Privacy policy', onTap: () => _open('${config['privacy_url'] ?? ''}')),
                  const Divider(indent: 64),
                  _Row(icon: Icons.groups_outlined, title: 'Community rules', onTap: () => _open('${config['community_url'] ?? ''}')),
                ],
              ),
            ),
            const SizedBox(height: 22),
            OutlinedButton.icon(
              onPressed: () => _confirmSignOut(everywhere: false),
              icon: const Icon(Icons.logout_rounded, size: 18),
              label: const Text('Sign out'),
            ),
            const SizedBox(height: 14),
            Text('Version ${AppConfig.version}', textAlign: TextAlign.center, style: text.bodySmall),
          ],
        ),
      ),
    );
  }
}

class _Heading extends StatelessWidget {
  const _Heading(this.label);

  final String label;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(left: 4, bottom: 8),
      child: Text(
        label.toUpperCase(),
        style: const TextStyle(fontSize: 11.5, letterSpacing: .8, fontWeight: FontWeight.w600, color: Brand.muted),
      ),
    );
  }
}

class _Icon extends StatelessWidget {
  const _Icon(this.icon, {this.danger = false});

  final IconData icon;
  final bool danger;

  @override
  Widget build(BuildContext context) {
    final color = danger ? Brand.red : Brand.maroon;
    return Container(
      width: 34,
      height: 34,
      decoration: BoxDecoration(color: color.withValues(alpha: .08), borderRadius: BorderRadius.circular(10)),
      child: Icon(icon, size: 18, color: color),
    );
  }
}

class _Row extends StatelessWidget {
  const _Row({required this.icon, required this.title, required this.onTap, this.danger = false});

  final IconData icon;
  final String title;
  final VoidCallback onTap;
  final bool danger;

  @override
  Widget build(BuildContext context) {
    return ListTile(
      onTap: onTap,
      leading: _Icon(icon, danger: danger),
      title: Text(
        title,
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
        style: Theme.of(context).textTheme.titleSmall?.copyWith(color: danger ? Brand.red : null),
      ),
      trailing: const Icon(Icons.chevron_right_rounded, color: Brand.grey, size: 20),
    );
  }
}
