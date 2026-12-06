import 'dart:math' as math;
import 'dart:ui';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'theme.dart';

// ─────────────────────────────────────────────────────────────
// BACKDROP
// Warm ivory, the website's faint alumni pattern, and large soft lights in
// maroon, brass and teal that drift very slowly. Glass panels blur this.
// ─────────────────────────────────────────────────────────────
class GlassBackdrop extends StatefulWidget {
  const GlassBackdrop({super.key, this.still = false});

  /// Kept for older call sites; the backdrop no longer moves.
  final bool still;

  @override
  State<GlassBackdrop> createState() => _GlassBackdropState();
}

class _GlassBackdropState extends State<GlassBackdrop> {
  // The glows stay still. A moving backdrop made every frosted panel above
  // it redraw on every frame, which is what made scrolling feel heavy.
  @override
  Widget build(BuildContext context) {
    return RepaintBoundary(
      child: LayoutBuilder(builder: (context, box) {
        final w = box.maxWidth;
        final h = box.maxHeight;
        final big = math.max(w, h) * .9;
        return Stack(
          fit: StackFit.expand,
          children: [
            const ColoredBox(color: Brand.ivory),
            _Glow(color: Brand.maroon, alpha: .2, size: big, left: -big * .45, top: -big * .42 + 20),
            _Glow(color: Brand.brass, alpha: .26, size: big * .85, left: w - big * .45 + 30, top: h * .16),
            _Glow(color: Brand.teal, alpha: .1, size: big * .8, left: -big * .3 + 12, top: h - big * .45 + 15),
            _Glow(color: Brand.gold, alpha: .24, size: big * .6, left: w * .35 + 22, top: h - big * .25 - 8),
            const Image(
              image: ExactAssetImage('assets/images/pattern.png', scale: 2),
              repeat: ImageRepeat.repeat,
              fit: BoxFit.none,
              alignment: Alignment.topLeft,
              opacity: AlwaysStoppedAnimation(.55),
            ),
          ],
        );
      }),
    );
  }
}

class _Glow extends StatelessWidget {
  const _Glow({required this.color, required this.alpha, required this.size, required this.left, required this.top});

  final Color color;
  final double alpha;
  final double size;
  final double left;
  final double top;

  @override
  Widget build(BuildContext context) {
    return Positioned(
      left: left,
      top: top,
      width: size,
      height: size,
      child: DecoratedBox(
        decoration: BoxDecoration(
          shape: BoxShape.circle,
          gradient: RadialGradient(colors: [color.withValues(alpha: alpha), color.withValues(alpha: 0)]),
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────
// GLASS PANELS
// ─────────────────────────────────────────────────────────────

/// A frosted panel with a light edge and a soft sheen across the top.
/// With [blur] it blurs what is behind it; without, it keeps the same look
/// for long lists where a live blur would slow scrolling.
class Glass extends StatelessWidget {
  const Glass({
    super.key,
    required this.child,
    this.radius = 22,
    this.padding = const EdgeInsets.all(18),
    this.blur = false,
    this.tint = .5,
    this.shadow = true,
    this.dark = false,
  });

  final Widget child;
  final double radius;
  final EdgeInsetsGeometry padding;
  final bool blur;
  final double tint;
  final bool shadow;

  /// Maroon glass, for panels that sit on photos.
  final bool dark;

  double get _alpha => blur ? tint : (tint + .22).clamp(0, .92).toDouble();

  @override
  Widget build(BuildContext context) {
    final shape = BorderRadius.circular(radius);
    final base = dark ? Brand.deep : Colors.white;
    final panel = DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: shape,
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: dark
              ? [base.withValues(alpha: .42), base.withValues(alpha: .28)]
              : [base.withValues(alpha: _alpha + .22), base.withValues(alpha: _alpha)],
        ),
      ),
      child: CustomPaint(
        foregroundPainter: _Edge(radius: radius, dark: dark),
        child: Padding(padding: padding, child: child),
      ),
    );
    return DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: shape,
        boxShadow: shadow
            ? [
                BoxShadow(color: Brand.deep.withValues(alpha: dark ? .2 : .07), blurRadius: 16, offset: const Offset(0, 8)),
                BoxShadow(color: Brand.deep.withValues(alpha: .03), blurRadius: 4, offset: const Offset(0, 1)),
              ]
            : null,
      ),
      child: ClipRRect(
        borderRadius: shape,
        child: blur ? BackdropFilter(filter: ImageFilter.blur(sigmaX: 22, sigmaY: 22), child: panel) : panel,
      ),
    );
  }
}

/// The bright upper edge that fades out lower down, as light on real glass.
class _Edge extends CustomPainter {
  _Edge({required this.radius, required this.dark});

  final double radius;
  final bool dark;

  @override
  void paint(Canvas canvas, Size size) {
    final rect = Offset.zero & size;
    final rrect = RRect.fromRectAndRadius(rect.deflate(.6), Radius.circular(radius));
    final paint = Paint()
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.2
      ..shader = LinearGradient(
        begin: Alignment.topLeft,
        end: Alignment.bottomRight,
        colors: [
          Colors.white.withValues(alpha: dark ? .45 : .95),
          Colors.white.withValues(alpha: dark ? .08 : .35),
          Colors.white.withValues(alpha: dark ? .2 : .7),
        ],
        stops: const [0, .55, 1],
      ).createShader(rect);
    canvas.drawRRect(rrect, paint);
  }

  @override
  bool shouldRepaint(_Edge old) => old.radius != radius || old.dark != dark;
}

// ─────────────────────────────────────────────────────────────
// MOTION
// ─────────────────────────────────────────────────────────────

/// Fades and lifts its child into place, after [delay]. Used to bring the
/// parts of a screen in one after another.
class Reveal extends StatefulWidget {
  const Reveal({super.key, required this.child, this.delay = Duration.zero, this.offset = 18});

  final Widget child;
  final Duration delay;
  final double offset;

  /// A delay for the item at [index] in a list.
  static Duration step(int index) => Duration(milliseconds: 35 * math.min(index, 6));

  @override
  State<Reveal> createState() => _RevealState();
}

class _RevealState extends State<Reveal> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(vsync: this, duration: const Duration(milliseconds: 320));
  late final Animation<double> _curve = CurvedAnimation(parent: _c, curve: Curves.easeOutCubic);
  late final Animation<Offset> _slide = Tween(begin: Offset(0, widget.offset / 400), end: Offset.zero).animate(_curve);

  @override
  void initState() {
    super.initState();
    if (widget.delay == Duration.zero) {
      _c.forward();
    } else {
      Future.delayed(widget.delay, () {
        if (mounted) _c.forward();
      });
    }
  }

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    // FadeTransition and SlideTransition repaint without rebuilding the child.
    return FadeTransition(opacity: _curve, child: SlideTransition(position: _slide, child: widget.child));
  }
}

/// Sinks a little under the finger and eases back, with a light tick.
class Pressable extends StatefulWidget {
  const Pressable({super.key, required this.child, this.onTap, this.scale = .965});

  final Widget child;
  final VoidCallback? onTap;
  final double scale;

  @override
  State<Pressable> createState() => _PressableState();
}

class _PressableState extends State<Pressable> {
  bool _down = false;

  void _set(bool down) {
    if (widget.onTap == null || _down == down) return;
    setState(() => _down = down);
  }

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTapDown: (_) => _set(true),
      onTapUp: (_) => _set(false),
      onTapCancel: () => _set(false),
      onTap: widget.onTap == null
          ? null
          : () {
              HapticFeedback.selectionClick();
              widget.onTap!();
            },
      child: AnimatedScale(
        scale: _down ? widget.scale : 1,
        duration: Duration(milliseconds: _down ? 90 : 200),
        curve: Curves.easeOut,
        child: widget.child,
      ),
    );
  }
}

/// Page transition used for every pushed screen: the new page fades in
/// while rising a little; going back reverses it.
class GlassRoute<T> extends PageRouteBuilder<T> {
  GlassRoute({required WidgetBuilder builder})
      : super(
          transitionDuration: const Duration(milliseconds: 320),
          reverseTransitionDuration: const Duration(milliseconds: 240),
          pageBuilder: (context, _, _) => builder(context),
          transitionsBuilder: (context, animation, secondary, child) {
            final curve = CurvedAnimation(parent: animation, curve: Curves.easeOutCubic, reverseCurve: Curves.easeInCubic);
            return FadeTransition(
              opacity: curve,
              child: SlideTransition(
                position: Tween(begin: const Offset(0, .04), end: Offset.zero).animate(curve),
                child: child,
              ),
            );
          },
        );
}

// ─────────────────────────────────────────────────────────────
// SCREENS
// ─────────────────────────────────────────────────────────────

/// A screen on the glass backdrop with a frosted top bar.
class GlassScaffold extends StatelessWidget {
  const GlassScaffold({
    super.key,
    required this.body,
    this.title,
    this.titleWidget,
    this.actions,
    this.leading,
    this.showBar = true,
    this.bottom,
    this.floating,
  });

  final Widget body;
  final String? title;
  final Widget? titleWidget;
  final List<Widget>? actions;
  final Widget? leading;
  final bool showBar;
  final Widget? bottom;
  final Widget? floating;

  @override
  Widget build(BuildContext context) {
    return Stack(
      children: [
        const Positioned.fill(child: GlassBackdrop()),
        Scaffold(
          backgroundColor: Colors.transparent,
          extendBodyBehindAppBar: showBar,
          extendBody: bottom != null,
          appBar: showBar ? GlassAppBar(title: title, titleWidget: titleWidget, actions: actions, leading: leading) : null,
          body: showBar
              ? Padding(
                  padding: EdgeInsets.only(top: MediaQuery.paddingOf(context).top + kToolbarHeight),
                  child: MediaQuery.removePadding(context: context, removeTop: true, child: body),
                )
              : body,
          bottomNavigationBar: bottom,
          floatingActionButton: floating,
        ),
      ],
    );
  }
}

class GlassAppBar extends StatelessWidget implements PreferredSizeWidget {
  const GlassAppBar({super.key, this.title, this.titleWidget, this.actions, this.leading});

  final String? title;
  final Widget? titleWidget;
  final List<Widget>? actions;
  final Widget? leading;

  @override
  Size get preferredSize => const Size.fromHeight(kToolbarHeight);

  @override
  Widget build(BuildContext context) {
    return AppBar(
      title: titleWidget ?? (title == null ? null : Text(title!, maxLines: 1, overflow: TextOverflow.ellipsis)),
      actions: actions,
      leading: leading,
      backgroundColor: Colors.transparent,
      scrolledUnderElevation: 0,
      flexibleSpace: ClipRect(
        child: BackdropFilter(
          filter: ImageFilter.blur(sigmaX: 20, sigmaY: 20),
          child: DecoratedBox(
            decoration: BoxDecoration(
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [Colors.white.withValues(alpha: .55), Colors.white.withValues(alpha: .32)],
              ),
              border: Border(bottom: BorderSide(color: Colors.white.withValues(alpha: .75))),
            ),
            child: const SizedBox.expand(),
          ),
        ),
      ),
    );
  }
}
