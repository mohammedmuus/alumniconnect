import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../messages/chat_screen.dart';

/// Runs one connection action and returns the new state, or null when it
/// did not go through. The server's own message is shown as a toast.
Future<String?> connectionAction(BuildContext context, Map<String, dynamic> person, String action) async {
  try {
    final data = await SessionScope.read(context).api.post('/members/${person['id']}/$action/');
    if (!context.mounted) return null;
    final message = '${data['message'] ?? ''}';
    if (message.isNotEmpty) toast(context, message);
    return '${data['state'] ?? 'none'}';
  } on ApiError catch (e) {
    if (context.mounted) toast(context, e.message);
    return null;
  }
}

/// The one button a member card needs: Connect, Pending, Accept or Message.
class ConnectButton extends StatefulWidget {
  const ConnectButton({super.key, required this.person, this.onChanged});

  final Map<String, dynamic> person;
  final ValueChanged<String>? onChanged;

  @override
  State<ConnectButton> createState() => _ConnectButtonState();
}

class _ConnectButtonState extends State<ConnectButton> {
  late String _state = '${widget.person['state'] ?? 'none'}';

  @override
  void didUpdateWidget(ConnectButton old) {
    super.didUpdateWidget(old);
    _state = '${widget.person['state'] ?? _state}';
  }

  /// The button changes at once; if the server says no, it goes back.
  Future<void> _act(String action) async {
    final before = _state;
    const expected = {'connect': 'sent', 'accept': 'connected', 'withdraw': 'none'};
    final guess = expected[action];
    if (guess != null) {
      HapticFeedback.selectionClick();
      setState(() => _state = guess);
    }
    final state = await connectionAction(context, widget.person, action);
    if (!mounted) return;
    final now = state ?? before;
    setState(() => _state = now);
    widget.person['state'] = now;
    if (state != null) widget.onChanged?.call(state);
  }

  Future<void> _withdraw() async {
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Withdraw invitation?'),
        content: Text('${widget.person['first_name'] ?? 'They'} will no longer see your invitation.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Keep')),
          FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Withdraw')),
        ],
      ),
    );
    if (yes == true) await _act('withdraw');
  }

  @override
  Widget build(BuildContext context) {
    final Widget button = switch (_state) {
      'connected' => SmallButton(
          label: 'Message',
          icon: Icons.chat_bubble_outline_rounded,
          outlined: true,
          onPressed: () async {
            Navigator.of(context).push(GlassRoute(builder: (_) => ChatScreen(person: widget.person)));
          },
        ),
      'sent' => SmallButton(label: 'Pending', icon: Icons.schedule_rounded, outlined: true, onPressed: _withdraw),
      'received' => SmallButton(label: 'Accept', onPressed: () => _act('accept')),
      _ => SmallButton(label: 'Connect', icon: Icons.person_add_alt_1_rounded, onPressed: () => _act('connect')),
    };
    return AnimatedSwitcher(duration: const Duration(milliseconds: 250), child: KeyedSubtree(key: ValueKey(_state), child: button));
  }
}

/// A compact rounded button for cards and rows.
class SmallButton extends StatelessWidget {
  const SmallButton({super.key, required this.label, required this.onPressed, this.outlined = false, this.icon});

  final String label;
  final Future<void> Function() onPressed;
  final bool outlined;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    const text = TextStyle(fontFamily: 'Bricolage', fontSize: 12.5, fontWeight: FontWeight.w600);
    final shape = RoundedRectangleBorder(borderRadius: BorderRadius.circular(20));
    return SizedBox(
      height: 34,
      child: Theme(
        data: Theme.of(context).copyWith(
          filledButtonTheme: FilledButtonThemeData(
            style: FilledButton.styleFrom(minimumSize: const Size(88, 34), padding: const EdgeInsets.symmetric(horizontal: 12), textStyle: text, shape: shape),
          ),
          outlinedButtonTheme: OutlinedButtonThemeData(
            style: OutlinedButton.styleFrom(
              minimumSize: const Size(88, 34),
              padding: const EdgeInsets.symmetric(horizontal: 12),
              textStyle: text,
              shape: shape,
              side: const BorderSide(color: Brand.maroon),
              foregroundColor: Brand.maroon,
            ),
          ),
        ),
        child: BusyButton(label: label, onPressed: onPressed, outlined: outlined, icon: icon),
      ),
    );
  }
}
