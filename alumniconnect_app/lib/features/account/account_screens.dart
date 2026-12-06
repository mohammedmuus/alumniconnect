import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

/// A new password signs the account out of every phone and browser, so the
/// app returns to the sign in screen afterwards.
class ChangePasswordScreen extends StatefulWidget {
  const ChangePasswordScreen({super.key});

  @override
  State<ChangePasswordScreen> createState() => _ChangePasswordScreenState();
}

class _ChangePasswordScreenState extends State<ChangePasswordScreen> {
  final _current = TextEditingController();
  final _password1 = TextEditingController();
  final _password2 = TextEditingController();
  String? _error;
  Map<String, String> _fields = const {};

  @override
  void dispose() {
    _current.dispose();
    _password1.dispose();
    _password2.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    setState(() {
      _error = null;
      _fields = const {};
    });
    final session = SessionScope.read(context);
    try {
      final data = await session.api.post('/me/password/', body: {
        'current': _current.text,
        'password1': _password1.text,
        'password2': _password2.text,
      });
      await session.endLocally('${data['message'] ?? 'Your password is changed. Sign in again with the new password.'}');
    } on ApiError catch (e) {
      if (mounted) {
        setState(() {
          _error = e.message;
          _fields = e.fields;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return GlassScaffold(
      title: 'Change password',
      body: AutofillGroup(
        child: FormColumn(
          children: [
            Text('You will be signed out on every device and can sign in again with the new password.',
                style: Theme.of(context).textTheme.bodyMedium?.copyWith(color: Brand.muted)),
            const SizedBox(height: 18),
            if (_error != null) ...[Notice(_error!), const SizedBox(height: 14)],
            AppField(controller: _current, label: 'Current password', password: true, autofill: const [AutofillHints.password], error: _fields['current']),
            const SizedBox(height: 12),
            AppField(
              controller: _password1,
              label: 'New password',
              password: true,
              autofill: const [AutofillHints.newPassword],
              helper: 'At least 10 characters, not only numbers.',
              error: _fields['password1'],
            ),
            const SizedBox(height: 12),
            AppField(
              controller: _password2,
              label: 'Repeat the new password',
              password: true,
              autofill: const [AutofillHints.newPassword],
              action: TextInputAction.done,
              onSubmitted: (_) => _save(),
              error: _fields['password2'],
            ),
            const SizedBox(height: 18),
            BusyButton(label: 'Save new password', onPressed: _save),
          ],
        ),
      ),
    );
  }
}

/// Both app stores ask for this. The account and personal details are
/// removed; gift records stay without a name.
class CloseAccountScreen extends StatefulWidget {
  const CloseAccountScreen({super.key});

  @override
  State<CloseAccountScreen> createState() => _CloseAccountScreenState();
}

class _CloseAccountScreenState extends State<CloseAccountScreen> {
  final _password = TextEditingController();
  String? _error;

  @override
  void dispose() {
    _password.dispose();
    super.dispose();
  }

  Future<void> _close() async {
    if (_password.text.isEmpty) {
      setState(() => _error = 'Enter your password.');
      return;
    }
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: Colors.white.withValues(alpha: .95),
        title: const Text('Close your account?'),
        content: const Text('This cannot be undone.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Keep my account')),
          FilledButton(
            style: FilledButton.styleFrom(backgroundColor: Brand.red),
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Close account'),
          ),
        ],
      ),
    );
    if (yes != true || !mounted) return;
    setState(() => _error = null);
    final session = SessionScope.read(context);
    try {
      final data = await session.api.post('/me/close/', body: {'password': _password.text});
      await session.endLocally('${data['message'] ?? 'Your account is closed.'}');
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.field('password') ?? e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return GlassScaffold(
      title: 'Close my account',
      body: FormColumn(
        children: [
          Text('When you close your account:', style: text.titleSmall),
          const SizedBox(height: 8),
          for (final line in const [
            'Your profile, posts, messages and files are removed.',
            'Gifts and event registrations stay in our records without your name.',
            'You get an email to confirm it is done.',
          ])
            Padding(
              padding: const EdgeInsets.only(bottom: 6),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Padding(padding: EdgeInsets.only(top: 7, right: 10), child: Icon(Icons.circle, size: 5, color: Brand.muted)),
                  Expanded(child: Text(line, style: text.bodyMedium)),
                ],
              ),
            ),
          const SizedBox(height: 14),
          if (_error != null) ...[Notice(_error!), const SizedBox(height: 14)],
          AppField(
            controller: _password,
            label: 'Your password',
            password: true,
            autofill: const [AutofillHints.password],
            action: TextInputAction.done,
            onSubmitted: (_) => _close(),
          ),
          const SizedBox(height: 18),
          BusyButton(label: 'Close my account', onPressed: _close),
        ],
      ),
    );
  }
}

/// Privacy and roles, the same switches as the portal's settings.
class PrivacyScreen extends StatefulWidget {
  const PrivacyScreen({super.key});

  @override
  State<PrivacyScreen> createState() => _PrivacyScreenState();
}

class _PrivacyScreenState extends State<PrivacyScreen> {
  static const _items = [
    ('private_profile', 'Keep my profile private', 'Only your connections see your about and details. Everyone still sees posts you share with them.'),
    ('show_in_search', 'Show me in search', 'Members can find you by name, job or city.'),
    ('show_last_seen', 'Show when I was online', 'When off, others do not see when you were online and you do not see theirs.'),
    ('show_workplace', 'Show my workplace', null),
    ('show_email', 'Show my email to connections', null),
    ('show_phone', 'Show my phone to connections', null),
    ('posts_jobs', 'I post jobs', null),
    ('mentors', 'I offer mentoring', null),
  ];

  Map<String, dynamic>? _settings;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final data = await SessionScope.read(context).api.get('/me/');
      if (!mounted) return;
      setState(() => _settings = Map<String, dynamic>.from(((data['profile'] as Map?)?['settings'] as Map?) ?? const {}));
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _set(String key, bool value) async {
    final before = Map<String, dynamic>.from(_settings!);
    setState(() => _settings![key] = value);
    try {
      final data = await SessionScope.read(context).api.post('/me/privacy/', body: {..._settings!});
      if (mounted) setState(() => _settings = Map<String, dynamic>.from(data['settings'] as Map));
    } on ApiError catch (e) {
      if (!mounted) return;
      setState(() => _settings = before);
      toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = _settings;
    return GlassScaffold(
      title: 'Privacy',
      body: s == null
          ? (_error != null
              ? EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not load your settings', text: _error, action: 'Try again', onAction: _load)
              : const Center(child: SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2))))
          : ListView(
              padding: Layout.page(context, top: 14),
              children: [
                Glass(
                  padding: const EdgeInsets.symmetric(vertical: 4),
                  child: Column(
                    children: [
                      for (var i = 0; i < _items.length; i++) ...[
                        if (i > 0) const Divider(indent: 18, endIndent: 18),
                        SwitchListTile(
                          value: s[_items[i].$1] == true,
                          onChanged: (v) => _set(_items[i].$1, v),
                          title: Text(_items[i].$2, style: Theme.of(context).textTheme.titleSmall),
                          subtitle: _items[i].$3 == null ? null : Text(_items[i].$3!, style: Theme.of(context).textTheme.bodySmall),
                        ),
                      ],
                    ],
                  ),
                ),
              ],
            ),
    );
  }
}


/// Notification settings per type: phone alert and email for each kind.
/// Everything still shows in the notifications list.
class NotificationSettingsScreen extends StatefulWidget {
  const NotificationSettingsScreen({super.key});

  @override
  State<NotificationSettingsScreen> createState() => _NotificationSettingsScreenState();
}

class _NotificationSettingsScreenState extends State<NotificationSettingsScreen> {
  List<Map<String, dynamic>>? _rows;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final data = await SessionScope.read(context).api.get('/notifications/settings/');
      if (!mounted) return;
      setState(() {
        _rows = [for (final r in (data['prefs'] as List?) ?? const []) Map<String, dynamic>.from(r as Map)];
        _error = null;
      });
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _set(Map<String, dynamic> row, String channel, bool value) async {
    final before = row[channel];
    setState(() => row[channel] = value);
    try {
      await SessionScope.read(context).api.post('/notifications/settings/', body: {
        'prefs': {
          '${row['kind']}': {channel: value},
        },
      });
    } on ApiError catch (e) {
      if (!mounted) return;
      setState(() => row[channel] = before);
      toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final rows = _rows;
    final tt = Theme.of(context).textTheme;
    return GlassScaffold(
      title: 'Notifications',
      body: rows == null
          ? (_error != null
              ? EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not load your settings', text: _error, action: 'Try again', onAction: _load)
              : ListView(padding: Layout.page(context, top: 14), children: const [Skeleton(height: 420, radius: 18)]))
          : ListView(
              padding: Layout.page(context, top: 14),
              children: [
                Text('Everything still shows in your notifications. Choose what also buzzes your phone or comes by email.', style: tt.bodySmall),
                const SizedBox(height: 10),
                Glass(
                  padding: const EdgeInsets.fromLTRB(16, 8, 8, 8),
                  child: Column(
                    children: [
                      Row(
                        children: [
                          const Expanded(child: SizedBox()),
                          SizedBox(width: 64, child: Text('Phone', textAlign: TextAlign.center, style: tt.labelSmall)),
                          SizedBox(width: 64, child: Text('Email', textAlign: TextAlign.center, style: tt.labelSmall)),
                        ],
                      ),
                      for (var i = 0; i < rows.length; i++) ...[
                        if (i > 0) const Divider(height: 1),
                        Padding(
                          padding: const EdgeInsets.symmetric(vertical: 6),
                          child: Row(
                            children: [
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text('${rows[i]['label']}', style: tt.titleSmall),
                                    Text('${rows[i]['help']}', style: tt.bodySmall, maxLines: 2, overflow: TextOverflow.ellipsis),
                                  ],
                                ),
                              ),
                              SizedBox(
                                width: 64,
                                child: Switch(value: rows[i]['push'] == true, onChanged: (v) => _set(rows[i], 'push', v)),
                              ),
                              SizedBox(
                                width: 64,
                                child: Switch(value: rows[i]['email'] == true, onChanged: (v) => _set(rows[i], 'email', v)),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
              ],
            ),
    );
  }
}
