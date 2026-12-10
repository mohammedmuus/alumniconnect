import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';

import '../../core/api.dart';
import '../../core/forms.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

/// Forgot password: a code by email, then a new password. A new password
/// signs the account out of every phone and browser.
class ForgotScreen extends StatefulWidget {
  const ForgotScreen({super.key, this.identifier = ''});

  final String identifier;

  @override
  State<ForgotScreen> createState() => _ForgotScreenState();
}

class _ForgotScreenState extends State<ForgotScreen> {
  late final _identifier = TextEditingController(text: widget.identifier);
  final _code = TextEditingController();
  final _password1 = TextEditingController();
  final _password2 = TextEditingController();
  bool _sent = false;
  String? _error;
  String? _note;
  Map<String, String> _fields = const {};

  @override
  void dispose() {
    _identifier.dispose();
    _code.dispose();
    _password1.dispose();
    _password2.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    if (_identifier.text.trim().isEmpty) {
      setState(() => _error = 'Enter your email.');
      return;
    }
    setState(() => _error = null);
    try {
      final data = await SessionScope.read(context).api.post('/auth/forgot/', auth: false, body: {'identifier': _identifier.text.trim()});
      if (!mounted) return;
      setState(() {
        _sent = true;
        _note = '${data['message'] ?? 'Check your email for the code.'}';
      });
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _reset() async {
    if (!RegExp(r'^\d{6}$').hasMatch(_code.text.trim())) {
      setState(() => _error = 'Enter the 6 digit code.');
      return;
    }
    setState(() {
      _error = null;
      _fields = const {};
    });
    try {
      final data = await SessionScope.read(context).api.post(
        '/auth/reset/',
        auth: false,
        body: {'identifier': _identifier.text.trim(), 'code': _code.text.trim(), 'password1': _password1.text, 'password2': _password2.text},
      );
      if (mounted) Navigator.of(context).pop('${data['message'] ?? 'Your password is changed. Sign in with the new password.'}');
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
    final text = Theme.of(context).textTheme;
    return GlassScaffold(
      body: AutofillGroup(
        child: FormColumn(
          children: [
            Text('Reset your password', style: text.headlineSmall),
            const SizedBox(height: 6),
            Text(
              _sent ? 'Enter the code from your email and choose a new password.' : 'We will email you a 6 digit code.',
              style: text.bodyMedium?.copyWith(color: Brand.muted),
            ),
            const SizedBox(height: 20),
            if (_error != null) ...[
              Notice(_error!),
              const SizedBox(height: 14),
            ] else if (_note != null) ...[
              Notice(_note!, good: true),
              const SizedBox(height: 14),
            ],
            AppField(
              controller: _identifier,
              label: 'Email',
              keyboard: TextInputType.emailAddress,
              autofill: const [AutofillHints.email],
              maxLength: 254,
              action: _sent ? TextInputAction.next : TextInputAction.done,
              onSubmitted: _sent ? null : (_) => _send(),
            ),
            const SizedBox(height: 12),
            if (!_sent)
              BusyButton(label: 'Send me a code', onPressed: _send)
            else ...[
              AppField(
                controller: _code,
                label: '6 digit code',
                keyboard: TextInputType.number,
                autofill: const [AutofillHints.oneTimeCode],
                formatters: [FilteringTextInputFormatter.digitsOnly],
                maxLength: 6,
              ),
              PasteCodeButton(controller: _code),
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
                label: 'Repeat the password',
                password: true,
                autofill: const [AutofillHints.newPassword],
                action: TextInputAction.done,
                onSubmitted: (_) => _reset(),
                error: _fields['password2'],
              ),
              const SizedBox(height: 18),
              BusyButton(label: 'Save new password', onPressed: _reset),
              TextButton(onPressed: _send, child: const Text('Send a new code')),
            ],
          ],
        ),
      ),
    );
  }
}
