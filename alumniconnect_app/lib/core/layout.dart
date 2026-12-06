import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import 'glass.dart';

/// Screen size classes, so every screen fits small phones, foldables,
/// split screen and tablets in any orientation.
enum SizeClass { small, compact, medium, expanded }

class Layout {
  Layout._();

  static const double readable = 720;

  static SizeClass of(BuildContext context) {
    final width = MediaQuery.sizeOf(context).width;
    if (width < 360) return SizeClass.small;
    if (width < 600) return SizeClass.compact;
    if (width < 840) return SizeClass.medium;
    return SizeClass.expanded;
  }

  /// A side rail instead of the bottom bar on wide windows and on short
  /// landscape windows, where a bottom bar would eat the screen.
  static bool useRail(BuildContext context) {
    final size = MediaQuery.sizeOf(context);
    return size.width >= 840 || (size.width > size.height && size.height < 500);
  }

  /// Side padding that keeps content in a readable column on wide screens.
  static EdgeInsets page(BuildContext context, {double top = 16, double bottom = 24, double max = readable}) {
    final width = MediaQuery.sizeOf(context).width;
    final base = width < 360 ? 14.0 : 18.0;
    final side = math.max(base, (width - max) / 2);
    return EdgeInsets.fromLTRB(side, top, side, bottom);
  }

  /// Text size follows the phone setting within limits, tighter on tiny screens.
  static TextScaler clampText(BuildContext context) {
    final media = MediaQuery.of(context);
    final tight = media.size.width < 360 || media.size.height < 420;
    return media.textScaler.clamp(minScaleFactor: .85, maxScaleFactor: tight ? 1.1 : 1.3);
  }
}

/// Centres a form on a frosted card at a comfortable width.
class FormColumn extends StatelessWidget {
  const FormColumn({super.key, required this.children, this.max = 480, this.top});

  final List<Widget> children;
  final double max;

  /// Shown above the card, for example the logo.
  final Widget? top;

  @override
  Widget build(BuildContext context) {
    return SafeArea(
      child: LayoutBuilder(
        builder: (context, box) => SingleChildScrollView(
          keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
          padding: Layout.page(context, top: 20, bottom: 28, max: max),
          child: ConstrainedBox(
            constraints: BoxConstraints(minHeight: math.max(0, box.maxHeight - 48)),
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (top != null) ...[top!, const SizedBox(height: 18)],
                Glass(
                  padding: EdgeInsets.symmetric(horizontal: MediaQuery.sizeOf(context).width < 360 ? 16 : 22, vertical: 22),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: children),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
