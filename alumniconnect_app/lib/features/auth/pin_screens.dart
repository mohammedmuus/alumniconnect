import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/session.dart';
import '../../core/theme.dart';

/// Four dots and a number pad, sized to fit small phones and wide screens
/// alike. [onDone] gets the four digits and returns an error to show, or
/// null when the PIN was taken.
class PinPad extends StatefulWidget {
  const PinPad({super.key, required this.title, required this.onDone, this.subtitle = ''});

  final String title;
  final String subtitle;
  final Future<String?> Function(String pin) onDone;

  @override
  State<PinPad> createState() => _PinPadState();
}

class _PinPadState extends State<PinPad> {
  String _pin = '';
  String? _error;
  bool _busy = false;

  Future<void> _press(String key) async {
    if (_busy) return;
    HapticFeedback.selectionClick();
    if (key == 'back') {
      if (_pin.isNotEmpty) setState(() => _pin = _pin.substring(0, _pin.length - 1));
      return;
    }
    if (_pin.length >= 4) return;
    setState(() {
      _pin += key;
      _error = null;
    });
    if (_pin.length == 4) {
      setState(() => _busy = true);
      final error = await widget.onDone(_pin);
      if (!mounted) return;
      setState(() {
        _busy = false;
        _pin = '';
        _error = error;
      });
      if (error != null) HapticFeedback.heavyImpact();
    }
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final keys = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '', '0', 'back'];
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        Text(widget.title, textAlign: TextAlign.center, style: text.titleLarge),
        if (widget.subtitle.isNotEmpty || _error != null) ...[
          const SizedBox(height: 6),
          Text(
            _error ?? widget.subtitle,
            textAlign: TextAlign.center,
            style: text.bodyMedium?.copyWith(color: _error != null ? Brand.red : Brand.muted),
          ),
        ],
        const SizedBox(height: 18),
        Semantics(
          label: '${_pin.length} of 4 digits entered',
          child: Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              for (var i = 0; i < 4; i++)
                AnimatedContainer(
                  duration: const Duration(milliseconds: 150),
                  margin: const EdgeInsets.symmetric(horizontal: 8),
                  width: 14,
                  height: 14,
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    color: i < _pin.length ? Brand.maroon : Colors.transparent,
                    border: Border.all(color: i < _pin.length ? Brand.maroon : Brand.grey, width: 1.5),
                  ),
                ),
            ],
          ),
        ),
        const SizedBox(height: 20),
        ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 280),
          child: GridView.count(
            crossAxisCount: 3,
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            mainAxisSpacing: 10,
            crossAxisSpacing: 10,
            childAspectRatio: 1.5,
            children: [
              for (final k in keys)
                if (k.isEmpty)
                  const SizedBox.shrink()
                else
                  Material(
                    color: k == 'back' ? Colors.transparent : Colors.white.withValues(alpha: .7),
                    shape: const StadiumBorder(),
                    child: InkWell(
                      customBorder: const StadiumBorder(),
                      onTap: () => _press(k),
                      child: Center(
                        child: k == 'back'
                            ? const Icon(Icons.backspace_outlined, size: 20, color: Brand.text2, semanticLabel: 'Delete')
                            : Text(k, style: text.titleLarge?.copyWith(fontWeight: FontWeight.w500)),
                      ),
                    ),
                  ),
            ],
          ),
        ),
      ],
    );
  }
}

/// Choosing the PIN: typed twice so a slip does not lock the person out.
class PinSetupScreen extends StatefulWidget {
  const PinSetupScreen({super.key});

  @override
  State<PinSetupScreen> createState() => _PinSetupScreenState();
}

class _PinSetupScreenState extends State<PinSetupScreen> {
  String? _first;

  @override
  Widget build(BuildContext context) {
    return GlassScaffold(
      title: 'App PIN',
      body: FormColumn(
        children: [
          PinPad(
            key: ValueKey(_first == null),
            title: _first == null ? 'Choose a 4 digit PIN' : 'Type it again',
            subtitle: _first == null ? 'It opens the app on this phone. Your password stays the same.' : 'To make sure it is right.',
            onDone: (pin) async {
              if (_first == null) {
                if (RegExp(r'^(\d)\1{3}$').hasMatch(pin) || '0123456789'.contains(pin) || '9876543210'.contains(pin)) {
                  return 'Choose a PIN that is harder to guess.';
                }
                setState(() => _first = pin);
                return null;
              }
              if (pin != _first) {
                setState(() => _first = null);
                return 'The two PINs were different. Start again.';
              }
              final session = SessionScope.read(context);
              final navigator = Navigator.of(context);
              await session.setPin(pin);
              navigator.pop(true);
              return null;
            },
          ),
        ],
      ),
    );
  }
}
