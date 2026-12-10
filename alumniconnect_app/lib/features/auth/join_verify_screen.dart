import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';

import '../../core/api.dart';
import '../../core/forms.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

/// The last join step: the code from the email confirms the account and
/// signs the new member in.
class JoinVerifyScreen extends StatefulWidget {
  const JoinVerifyScreen({super.key, required this.email, this.message = ''});

  final String email;
  final String message;

  @override
  State<JoinVerifyScreen> createState() => _JoinVerifyScreenState();
}

class _JoinVerifyScreenState extends State<JoinVerifyScreen> {
  final _code = TextEditingController();
  String? _error;
  String? _note;

  @override
  void initState() {
    super.initState();
    _note = widget.message.isEmpty ? null : widget.message;
  }

  @override
  void dispose() {
    _code.dispose();
    super.dispose();
  }

  Future<void> _verify() async {
    if (!RegExp(r'^\d{6}$').hasMatch(_code.text.trim())) {
      setState(() => _error = 'Enter the 6 digit code.');
      return;
    }
    setState(() => _error = null);
    final session = SessionScope.read(context);
    try {
      final data = await session.api.post(
        '/auth/join/verify/',
        auth: false,
        body: {'email': widget.email, 'code': _code.text.trim(), ...await session.deviceFields()},
      );
      await session.accept(data);
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Future<void> _resend() async {
    setState(() => _error = null);
    try {
      final data = await SessionScope.read(context).api.post('/auth/join/resend/', auth: false, body: {'email': widget.email});
      if (mounted) setState(() => _note = '${data['message'] ?? 'We sent a new code.'}');
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return GlassScaffold(
      body: FormColumn(
        children: [
          const Icon(Icons.mark_email_read_outlined, size: 34, color: Brand.brass),
          const SizedBox(height: 12),
          Text('Check your email', style: text.headlineSmall),
          const SizedBox(height: 6),
          Text('We sent a 6 digit code to ${widget.email}.', style: text.bodyMedium?.copyWith(color: Brand.muted)),
          const SizedBox(height: 20),
          if (_error != null) ...[
            Notice(_error!),
            const SizedBox(height: 14),
          ] else if (_note != null) ...[
            Notice(_note!, good: true),
            const SizedBox(height: 14),
          ],
          AppField(
            controller: _code,
            label: '6 digit code',
            keyboard: TextInputType.number,
            autofill: const [AutofillHints.oneTimeCode],
            formatters: [FilteringTextInputFormatter.digitsOnly],
            maxLength: 6,
            autofocus: true,
            action: TextInputAction.done,
            onSubmitted: (_) => _verify(),
          ),
          PasteCodeButton(controller: _code, onPasted: _verify),
          const SizedBox(height: 18),
          BusyButton(label: 'Confirm and continue', onPressed: _verify),
          TextButton(onPressed: _resend, child: const Text('Send a new code')),
        ],
      ),
    );
  }
}
