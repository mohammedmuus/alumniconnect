import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';

import 'theme.dart';

/// The logo mark with the name beside it, as on the website.
class BrandMark extends StatelessWidget {
  const BrandMark({super.key, this.size = 22, this.showName = true});

  final double size;
  final bool showName;

  @override
  Widget build(BuildContext context) {
    final mark = Image.asset('assets/images/logo.png', width: size * 1.5, height: size * 1.5, filterQuality: FilterQuality.medium);
    if (!showName) return mark;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        mark,
        const SizedBox(width: 6),
        Flexible(
          child: Text.rich(
            TextSpan(children: [
              const TextSpan(text: 'Alumni '),
              TextSpan(text: 'Connect', style: TextStyle(color: Brand.brass.withValues(alpha: .95))),
            ]),
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
            style: TextStyle(fontFamily: 'Marcellus', fontSize: size, color: Brand.ink),
          ),
        ),
      ],
    );
  }
}

/// A main button that shows "Please wait" and cannot be pressed twice
/// while its work runs.
class BusyButton extends StatefulWidget {
  const BusyButton({super.key, required this.label, required this.onPressed, this.outlined = false, this.icon});

  final String label;
  final Future<void> Function()? onPressed;
  final bool outlined;
  final IconData? icon;

  @override
  State<BusyButton> createState() => _BusyButtonState();
}

class _BusyButtonState extends State<BusyButton> {
  bool _busy = false;

  Future<void> _run() async {
    if (_busy || widget.onPressed == null) return;
    FocusScope.of(context).unfocus();
    setState(() => _busy = true);
    try {
      await widget.onPressed!();
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final busy = _busy;
    final child = Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        if (busy)
          Padding(
            padding: const EdgeInsets.only(right: 10),
            child: SizedBox(
              width: 16,
              height: 16,
              child: CircularProgressIndicator(strokeWidth: 2, color: widget.outlined ? Brand.maroon : Colors.white),
            ),
          )
        else if (widget.icon != null)
          Padding(padding: const EdgeInsets.only(right: 8), child: Icon(widget.icon, size: 18)),
        Flexible(child: Text(busy ? 'Please wait' : widget.label, maxLines: 1, overflow: TextOverflow.ellipsis)),
      ],
    );
    final onPressed = widget.onPressed == null || busy ? null : _run;
    if (widget.outlined) {
      return OutlinedButton(onPressed: onPressed, child: child);
    }
    return FilledButton(onPressed: onPressed, child: child);
  }
}

/// A short message box above a form: red for problems, brass for notes.
class Notice extends StatelessWidget {
  const Notice(this.text, {super.key, this.good = false, this.error = true});

  final String text;
  final bool good;
  final bool error;

  @override
  Widget build(BuildContext context) {
    final color = good ? Brand.teal : (error ? Brand.red : Brand.brass);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 11),
      decoration: BoxDecoration(
        color: color.withValues(alpha: .08),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: color.withValues(alpha: .25)),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.only(top: 1),
            child: Icon(good ? Icons.check_circle_outline : Icons.info_outline, size: 18, color: color),
          ),
          const SizedBox(width: 10),
          Expanded(child: Text(text, style: TextStyle(color: color == Brand.brass ? Brand.ink : color, fontSize: 13.5, height: 1.4))),
        ],
      ),
    );
  }
}

/// A text input with the server's message for this field under it.
class AppField extends StatelessWidget {
  const AppField({
    super.key,
    required this.controller,
    required this.label,
    this.error,
    this.hint,
    this.helper,
    this.keyboard,
    this.password = false,
    this.autofill,
    this.action = TextInputAction.next,
    this.onSubmitted,
    this.maxLength,
    this.capitalization = TextCapitalization.none,
    this.formatters,
    this.autofocus = false,
  });

  final TextEditingController controller;
  final String label;
  final String? error;
  final String? hint;
  final String? helper;
  final TextInputType? keyboard;
  final bool password;
  final Iterable<String>? autofill;
  final TextInputAction action;
  final ValueChanged<String>? onSubmitted;
  final int? maxLength;
  final TextCapitalization capitalization;
  final List<TextInputFormatter>? formatters;
  final bool autofocus;

  @override
  Widget build(BuildContext context) {
    if (password) {
      return _PasswordField(field: this);
    }
    return TextField(
      controller: controller,
      autofocus: autofocus,
      keyboardType: keyboard,
      textInputAction: action,
      onSubmitted: onSubmitted,
      autofillHints: autofill,
      textCapitalization: capitalization,
      inputFormatters: [
        if (maxLength != null) LengthLimitingTextInputFormatter(maxLength),
        ...?formatters,
      ],
      decoration: InputDecoration(labelText: label, hintText: hint, helperText: helper, errorText: error),
    );
  }
}

class _PasswordField extends StatefulWidget {
  const _PasswordField({required this.field});

  final AppField field;

  @override
  State<_PasswordField> createState() => _PasswordFieldState();
}

class _PasswordFieldState extends State<_PasswordField> {
  bool _hidden = true;

  @override
  Widget build(BuildContext context) {
    final f = widget.field;
    return TextField(
      controller: f.controller,
      obscureText: _hidden,
      enableSuggestions: false,
      autocorrect: false,
      textInputAction: f.action,
      onSubmitted: f.onSubmitted,
      autofillHints: f.autofill,
      inputFormatters: [LengthLimitingTextInputFormatter(128)],
      decoration: InputDecoration(
        labelText: f.label,
        helperText: f.helper,
        errorText: f.error,
        suffixIcon: IconButton(
          tooltip: _hidden ? 'Show password' : 'Hide password',
          icon: Icon(_hidden ? Icons.visibility_outlined : Icons.visibility_off_outlined, size: 20, color: Brand.grey),
          onPressed: () => setState(() => _hidden = !_hidden),
        ),
      ),
    );
  }
}

/// A grey block that pulses while content loads.
class Skeleton extends StatefulWidget {
  const Skeleton({super.key, this.height = 14, this.width, this.radius = 8});

  final double height;
  final double? width;
  final double radius;

  @override
  State<Skeleton> createState() => _SkeletonState();
}

class _SkeletonState extends State<Skeleton> with SingleTickerProviderStateMixin {
  late final AnimationController _pulse = AnimationController(vsync: this, duration: const Duration(milliseconds: 900))..repeat(reverse: true);

  @override
  void dispose() {
    _pulse.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return FadeTransition(
      opacity: Tween(begin: .45, end: 1.0).animate(_pulse),
      child: Container(
        height: widget.height,
        width: widget.width,
        decoration: BoxDecoration(color: const Color(0xFFEDE4D9), borderRadius: BorderRadius.circular(widget.radius)),
      ),
    );
  }
}

/// A round photo, or the person's initials when there is none.
class Avatar extends StatelessWidget {
  const Avatar({super.key, required this.photo, required this.initials, this.size = 44});

  final String photo;
  final String initials;
  final double size;

  @override
  Widget build(BuildContext context) {
    final fallback = Container(
      width: size,
      height: size,
      alignment: Alignment.center,
      decoration: const BoxDecoration(color: Brand.maroon, shape: BoxShape.circle),
      child: Text(initials, style: TextStyle(color: Colors.white, fontWeight: FontWeight.w600, fontSize: size * .36)),
    );
    if (photo.isEmpty) return fallback;
    // The initials sit underneath, so the circle is never empty while the
    // photo loads or if it cannot be loaded.
    return SizedBox(
      width: size,
      height: size,
      child: Stack(
        fit: StackFit.expand,
        children: [
          fallback,
          ClipOval(
            child: Image.network(
              photo,
              width: size,
              height: size,
              fit: BoxFit.cover,
              cacheWidth: (size * MediaQuery.devicePixelRatioOf(context)).round().clamp(64, 600),
              gaplessPlayback: true,
              frameBuilder: (context, child, frame, sync) => sync
                  ? child
                  : AnimatedOpacity(opacity: frame == null ? 0 : 1, duration: const Duration(milliseconds: 200), child: child),
              errorBuilder: (_, _, _) => const SizedBox.shrink(),
            ),
          ),
        ],
      ),
    );
  }
}

/// A plain empty or offline state with an optional action.
class EmptyState extends StatelessWidget {
  const EmptyState({super.key, required this.icon, required this.title, this.text, this.action, this.onAction});

  final IconData icon;
  final String title;
  final String? text;
  final String? action;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(28),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 30, color: Brand.brass),
            const SizedBox(height: 10),
            Text(title, textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleMedium),
            if (text != null) ...[
              const SizedBox(height: 6),
              Text(text!, textAlign: TextAlign.center, style: Theme.of(context).textTheme.bodySmall),
            ],
            if (action != null && onAction != null) ...[
              const SizedBox(height: 14),
              OutlinedButton(onPressed: onAction, child: Text(action!)),
            ],
          ],
        ),
      ),
    );
  }
}

void toast(BuildContext context, String message) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(message)));
}

/// A row of choices that always fits the width, with an optional count
/// beside each label. Used instead of tabs that scroll sideways.
class Segments extends StatelessWidget {
  const Segments({super.key, required this.items, required this.value, required this.onChanged});

  /// Each item is the value, its label and a count shown when above zero.
  final List<(String, String, int)> items;
  final String value;
  final ValueChanged<String> onChanged;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: .62),
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: Colors.white.withValues(alpha: .9)),
      ),
      child: Row(
        children: [
          for (final (key, label, count) in items)
            Expanded(
              child: GestureDetector(
                behavior: HitTestBehavior.opaque,
                onTap: () {
                  if (key != value) {
                    HapticFeedback.selectionClick();
                    onChanged(key);
                  }
                },
                child: AnimatedContainer(
                  duration: const Duration(milliseconds: 240),
                  curve: Curves.easeOutCubic,
                  height: 36,
                  alignment: Alignment.center,
                  padding: const EdgeInsets.symmetric(horizontal: 4),
                  decoration: BoxDecoration(
                    color: key == value ? Brand.maroon : Colors.transparent,
                    borderRadius: BorderRadius.circular(12),
                  ),
                  child: FittedBox(
                    fit: BoxFit.scaleDown,
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        Text(
                          label,
                          maxLines: 1,
                          style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w600, color: key == value ? Colors.white : Brand.text2),
                        ),
                        if (count > 0) ...[
                          const SizedBox(width: 5),
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1),
                            decoration: BoxDecoration(color: key == value ? Colors.white : Brand.maroon, borderRadius: BorderRadius.circular(10)),
                            child: Text(count > 99 ? '99+' : '$count',
                                style: TextStyle(fontSize: 10.5, fontWeight: FontWeight.w700, color: key == value ? Brand.maroon : Colors.white)),
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

/// A small coloured label for a status, such as Waiting or Paid.
class StatusPill extends StatelessWidget {
  const StatusPill(this.label, {super.key, this.color = Brand.brass});

  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(color: color.withValues(alpha: .12), borderRadius: BorderRadius.circular(20)),
      child: Text(label, maxLines: 1, style: TextStyle(color: color, fontSize: 11, fontWeight: FontWeight.w700)),
    );
  }
}

/// The search box used at the top of lists.
class SearchBox extends StatelessWidget {
  const SearchBox({super.key, required this.controller, required this.hint, required this.onChanged, this.trailing});

  final TextEditingController controller;
  final String hint;
  final ValueChanged<String> onChanged;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 6),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: .72),
        borderRadius: BorderRadius.circular(24),
        border: Border.all(color: Colors.white.withValues(alpha: .9)),
      ),
      child: Row(
        children: [
          Expanded(
            child: TextField(
              controller: controller,
              onChanged: onChanged,
              textInputAction: TextInputAction.search,
              maxLength: 80,
              decoration: InputDecoration(
                hintText: hint,
                counterText: '',
                filled: false,
                border: InputBorder.none,
                enabledBorder: InputBorder.none,
                focusedBorder: InputBorder.none,
                prefixIcon: const Icon(Icons.search_rounded, size: 20, color: Brand.muted),
              ),
            ),
          ),
          ?trailing,
        ],
      ),
    );
  }
}
