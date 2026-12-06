import 'dart:async';

import 'package:material_ui/material_ui.dart';

import 'package:url_launcher/url_launcher.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/money.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

/// The mobile money networks a payment prompt can go to.
class Network {
  const Network(this.key, this.label);

  final String key;
  final String label;

  static List<Network> from(Object? raw) => [for (final p in (raw as List?) ?? const []) Network('${(p as Map)['key']}', '${p['label']}')];
}

/// Waits while the member approves the mobile money prompt on their phone.
/// Checks the payment every three seconds for up to three minutes and
/// returns "paid", "failed" or "waiting".
Future<String> waitForPayment(BuildContext context, Map<String, dynamic> payment) async {
  // Selcom payments finish on Selcom's own secure page, in the browser. Its test stand in has buttons here instead.
  final url = '${payment['checkout_url'] ?? ''}';
  if (payment['gateway'] == 'selcom' && url.startsWith('https://') && payment['test_mode'] != true) {
    await launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
    if (!context.mounted) return 'waiting';
  }
  final result = await showDialog<String>(
    context: context,
    barrierDismissible: false,
    builder: (_) => _PaymentDialog(payment: payment),
  );
  return result ?? 'waiting';
}

class _PaymentDialog extends StatefulWidget {
  const _PaymentDialog({required this.payment});

  final Map<String, dynamic> payment;

  @override
  State<_PaymentDialog> createState() => _PaymentDialogState();
}

class _PaymentDialogState extends State<_PaymentDialog> {
  Timer? _timer;
  int _tries = 0;
  String _status = 'pending';
  String _message = '';

  String get _id => '${widget.payment['id']}';
  bool get _test => widget.payment['test_mode'] == true;

  @override
  void initState() {
    super.initState();
    _timer = Timer.periodic(const Duration(seconds: 3), (_) => _check());
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _check() async {
    _tries += 1;
    try {
      final data = await SessionScope.read(context).api.get('/payments/$_id/');
      if (!mounted) return;
      final status = '${data['status'] ?? 'pending'}';
      setState(() {
        _status = status;
        _message = '${data['message'] ?? ''}';
      });
      if (status == 'paid' || status == 'failed') _timer?.cancel();
    } on ApiError {
      // Keep waiting; the network may come back.
    }
    if (_tries >= 60 && _status == 'pending') {
      _timer?.cancel();
      if (mounted) setState(() => _status = 'slow');
    }
  }

  Future<void> _finishTest(bool paid) async {
    try {
      final data = await SessionScope.read(context).api.post('/payments/$_id/test/', body: {'result': paid ? 'paid' : 'failed'});
      if (mounted) setState(() => _status = '${data['status'] ?? _status}');
      _timer?.cancel();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final amount = tsh(widget.payment['amount']);
    final (IconData icon, Color colour, String title, String text) = switch (_status) {
      'paid' => (Icons.check_circle_rounded, Brand.teal, 'Payment received', 'Thank you. $amount is paid.'),
      'failed' => (Icons.error_outline_rounded, Brand.red, 'Payment did not go through', _message.isNotEmpty ? _message : 'You can try again.'),
      'slow' => (Icons.schedule_rounded, Brand.brass, 'Still waiting', 'If you approved the prompt, we will let you know as soon as the payment arrives.'),
      _ when widget.payment['gateway'] == 'selcom' => (
        Icons.credit_card_rounded,
        Brand.maroon,
        'Finish on Selcom',
        'Pay $amount on Selcom\'s secure page, then come back here.',
      ),
      _ => (Icons.phone_iphone_rounded, Brand.maroon, 'Check your phone', 'Approve the payment of $amount and enter your PIN.'),
    };
    final done = _status != 'pending';
    return Dialog(
      backgroundColor: Colors.transparent,
      child: Glass(
        tint: .92,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 40, color: colour),
            const SizedBox(height: 10),
            Text(title, textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: 6),
            Text(text, textAlign: TextAlign.center, style: Theme.of(context).textTheme.bodyMedium),
            const SizedBox(height: 16),
            if (!done) ...[
              const LinearProgressIndicator(minHeight: 3),
              if (_test) ...[
                const SizedBox(height: 14),
                const Text('Test payments: choose how this one ends.', style: TextStyle(fontSize: 12, color: Brand.muted)),
                const SizedBox(height: 8),
                Row(
                  children: [
                    Expanded(
                      child: BusyButton(label: 'Fail', outlined: true, onPressed: () => _finishTest(false)),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: BusyButton(label: 'Pay', onPressed: () => _finishTest(true)),
                    ),
                  ],
                ),
              ],
              const SizedBox(height: 8),
              TextButton(onPressed: () => Navigator.pop(context, 'waiting'), child: const Text('Close and check later')),
            ] else
              SizedBox(
                width: double.infinity,
                child: FilledButton(onPressed: () => Navigator.pop(context, _status == 'slow' ? 'waiting' : _status), child: const Text('Done')),
              ),
          ],
        ),
      ),
    );
  }
}

/// Phone number and network for a mobile money prompt.
class MobileMoneyFields extends StatelessWidget {
  const MobileMoneyFields({super.key, required this.phone, required this.networks, required this.network, required this.onNetwork, this.phoneError});

  final TextEditingController phone;
  final List<Network> networks;
  final String? network;
  final ValueChanged<String?> onNetwork;
  final String? phoneError;

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        AppField(controller: phone, label: 'Mobile money number', hint: '0712 345 678', keyboard: TextInputType.phone, error: phoneError),
        const SizedBox(height: 12),
        DropdownButtonFormField<String>(
          initialValue: network,
          isExpanded: true,
          decoration: const InputDecoration(labelText: 'Network'),
          items: [for (final n in networks) DropdownMenuItem(value: n.key, child: Text(n.label))],
          onChanged: onNetwork,
        ),
      ],
    );
  }
}

/// Phone prompt or card and mobile money on Selcom, as the server allows.
class PayByChoice extends StatelessWidget {
  const PayByChoice({super.key, required this.selcom, required this.onChanged, required this.mobileOn, required this.selcomOn});

  final bool selcom;
  final ValueChanged<bool> onChanged;
  final bool mobileOn;
  final bool selcomOn;

  @override
  Widget build(BuildContext context) {
    if (!(mobileOn && selcomOn)) return const SizedBox.shrink();
    return SegmentedButton<bool>(
      showSelectedIcon: false,
      segments: const [
        ButtonSegment(value: false, icon: Icon(Icons.phone_iphone_rounded, size: 17), label: Text('Phone prompt')),
        ButtonSegment(value: true, icon: Icon(Icons.credit_card_rounded, size: 17), label: Text('Card or mobile money')),
      ],
      selected: {selcom},
      onSelectionChanged: (v) => onChanged(v.first),
    );
  }
}
