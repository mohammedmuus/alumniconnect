import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../people/person_tap.dart';

/// The portal's member card: a maroon band with the photo over it, then
/// the class, headline and the two numbers.
class MeCard extends StatelessWidget {
  const MeCard({super.key, required this.user, required this.stats, required this.loading});

  final Map<String, dynamic> user;
  final Map<String, dynamic> stats;
  final bool loading;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final line = [
      '${user['class_label'] ?? ''}',
      '${user['headline'] ?? ''}',
      '${user['city'] ?? ''}',
    ].where((s) => s.isNotEmpty).join('. ');
    final memberId = '${user['member_id'] ?? ''}';
    return Glass(
      padding: EdgeInsets.zero,
      radius: 26,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SizedBox(
            height: 92,
            child: Stack(
              fit: StackFit.expand,
              children: [
                const DecoratedBox(
                  decoration: BoxDecoration(
                    gradient: LinearGradient(colors: [Color(0xFF8A1B2E), Brand.maroon, Brand.deep], begin: Alignment.topLeft, end: Alignment.bottomRight),
                  ),
                ),
                Opacity(
                  opacity: .22,
                  child: Image.asset('assets/images/hero.jpg', fit: BoxFit.cover, alignment: const Alignment(0, -.4)),
                ),
                if (memberId.isNotEmpty)
                  Positioned(
                    right: 14,
                    top: 14,
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                      decoration: BoxDecoration(
                        color: Colors.white.withValues(alpha: .14),
                        borderRadius: BorderRadius.circular(20),
                        border: Border.all(color: Colors.white.withValues(alpha: .25)),
                      ),
                      child: Text(memberId, style: const TextStyle(color: Brand.gold, fontSize: 12, fontWeight: FontWeight.w600, letterSpacing: .6)),
                    ),
                  ),
              ],
            ),
          ),
          Transform.translate(
            offset: const Offset(0, -34),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 18),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  DecoratedBox(
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      border: Border.all(color: Colors.white, width: 3),
                      boxShadow: [BoxShadow(color: Brand.deep.withValues(alpha: .2), blurRadius: 14, offset: const Offset(0, 5))],
                    ),
                    child: Avatar(photo: '${user['photo'] ?? ''}', initials: '${user['initials'] ?? ''}', size: 66),
                  ),
                  const SizedBox(height: 8),
                  Text('${user['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, style: text.titleLarge),
                  if (line.isNotEmpty) Text(line, maxLines: 2, overflow: TextOverflow.ellipsis, style: text.bodySmall),
                  const SizedBox(height: 14),
                  Row(
                    children: [
                      Expanded(child: _Stat(value: stats['connections'], label: 'Connections', loading: loading)),
                      Container(width: 1, height: 30, color: Brand.line),
                      Expanded(child: _Stat(value: stats['views'], label: 'Profile views', loading: loading)),
                      Container(width: 1, height: 30, color: Brand.line),
                      Expanded(child: _Stat(value: stats['invitations'], label: 'Requests', loading: loading)),
                    ],
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 0),
        ],
      ),
    );
  }
}

class _Stat extends StatelessWidget {
  const _Stat({required this.value, required this.label, required this.loading});

  final Object? value;
  final String label;
  final bool loading;

  @override
  Widget build(BuildContext context) {
    final n = value is int ? value as int : 0;
    return Column(
      children: [
        loading
            ? const Skeleton(height: 18, width: 34)
            : TweenAnimationBuilder<double>(
                tween: Tween(begin: 0, end: n.toDouble()),
                duration: const Duration(milliseconds: 900),
                curve: Curves.easeOutCubic,
                builder: (context, v, _) => Text(
                  '${v.round()}',
                  style: const TextStyle(fontFamily: 'Marcellus', fontSize: 20, color: Brand.maroon),
                ),
              ),
        const SizedBox(height: 2),
        Text(label, maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.bodySmall?.copyWith(fontSize: 11.5)),
      ],
    );
  }
}

class Shortcut {
  const Shortcut(this.icon, this.label, this.count, this.onTap);

  final IconData icon;
  final String label;
  final Object? count;
  final VoidCallback onTap;
}

/// A grid of glass tiles that always fits the screen, never a sideways row.
class ShortcutGrid extends StatelessWidget {
  const ShortcutGrid({super.key, required this.items, required this.loading});

  final List<Shortcut> items;
  final bool loading;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(builder: (context, box) {
      const gap = 10.0;
      final columns = box.maxWidth < 330 ? 3 : (box.maxWidth < 560 ? 4 : 5);
      final width = (box.maxWidth - gap * (columns - 1)) / columns;
      return Wrap(
        spacing: gap,
        runSpacing: gap,
        children: [
          for (var i = 0; i < items.length; i++)
            SizedBox(
              width: width,
              child: Reveal(
                delay: Reveal.step(i),
                offset: 10,
                child: Pressable(
                  onTap: items[i].onTap,
                  child: Glass(
                    blur: false,
                    radius: 18,
                    padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 4),
                    child: Column(
                      children: [
                        Stack(
                          clipBehavior: Clip.none,
                          children: [
                            Container(
                              width: 38,
                              height: 38,
                              decoration: BoxDecoration(
                                gradient: LinearGradient(
                                  colors: [Brand.maroon.withValues(alpha: .12), Brand.brass.withValues(alpha: .16)],
                                  begin: Alignment.topLeft,
                                  end: Alignment.bottomRight,
                                ),
                                borderRadius: BorderRadius.circular(12),
                              ),
                              child: Icon(items[i].icon, size: 19, color: Brand.maroon),
                            ),
                            if (!loading && items[i].count is int && (items[i].count as int) > 0)
                              Positioned(
                                right: -8,
                                top: -6,
                                child: Container(
                                  constraints: const BoxConstraints(minWidth: 18),
                                  padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1),
                                  decoration: BoxDecoration(
                                    color: Brand.maroon,
                                    borderRadius: BorderRadius.circular(10),
                                    border: Border.all(color: Colors.white, width: 1.5),
                                  ),
                                  child: Text(
                                    '${items[i].count}',
                                    textAlign: TextAlign.center,
                                    style: const TextStyle(color: Colors.white, fontSize: 10.5, fontWeight: FontWeight.w700),
                                  ),
                                ),
                              ),
                          ],
                        ),
                        const SizedBox(height: 7),
                        Text(
                          items[i].label,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600, color: Brand.ink),
                        ),
                      ],
                    ),
                  ),
                ),
              ),
            ),
        ],
      );
    });
  }
}

class GlassSection extends StatelessWidget {
  const GlassSection({super.key, required this.title, required this.child, this.action, this.onAction});

  final String title;
  final Widget child;
  final String? action;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    return Glass(
      padding: const EdgeInsets.fromLTRB(16, 12, 16, 14),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Expanded(child: Text(title, style: Theme.of(context).textTheme.titleMedium)),
              if (action != null)
                TextButton(
                  onPressed: onAction,
                  style: TextButton.styleFrom(visualDensity: VisualDensity.compact, padding: const EdgeInsets.symmetric(horizontal: 8)),
                  child: Text(action!),
                ),
            ],
          ),
          const SizedBox(height: 6),
          child,
        ],
      ),
    );
  }
}

class QuietText extends StatelessWidget {
  const QuietText(this.text, {super.key});

  final String text;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Text(text, style: Theme.of(context).textTheme.bodySmall),
    );
  }
}

class EventRow extends StatelessWidget {
  const EventRow({super.key, required this.event, required this.onTap});

  final Map<String, dynamic> event;
  final VoidCallback onTap;

  static const _months = ['JAN', 'FEB', 'MAR', 'APR', 'MAY', 'JUN', 'JUL', 'AUG', 'SEP', 'OCT', 'NOV', 'DEC'];

  @override
  Widget build(BuildContext context) {
    final when = DateTime.tryParse('${event['starts_at'] ?? ''}')?.toLocal();
    return Pressable(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 6),
        child: Row(
          children: [
            Container(
              width: 46,
              height: 50,
              decoration: BoxDecoration(
                gradient: const LinearGradient(colors: [Brand.maroon, Brand.deep], begin: Alignment.topCenter, end: Alignment.bottomCenter),
                borderRadius: BorderRadius.circular(12),
              ),
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Text(when == null ? '' : _months[when.month - 1], style: const TextStyle(color: Brand.gold, fontSize: 10, fontWeight: FontWeight.w700, letterSpacing: .6)),
                  Text(when == null ? '' : '${when.day}', style: const TextStyle(color: Colors.white, fontFamily: 'Marcellus', fontSize: 19, height: 1.1)),
                ],
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('${event['title'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.titleSmall),
                  Text('${event['place'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.bodySmall),
                ],
              ),
            ),
            const Icon(Icons.chevron_right_rounded, size: 20, color: Brand.grey),
          ],
        ),
      ),
    );
  }
}

/// Two or more people a row, each with a connect button that follows the
/// state of the connection.
class PeopleGrid extends StatelessWidget {
  const PeopleGrid({super.key, required this.people});

  final List<Map<String, dynamic>> people;

  @override
  Widget build(BuildContext context) {
    return LayoutBuilder(builder: (context, box) {
      const gap = 10.0;
      final columns = box.maxWidth < 300 ? 1 : (box.maxWidth < 520 ? 2 : 3);
      final width = (box.maxWidth - gap * (columns - 1)) / columns;
      return Wrap(
        spacing: gap,
        runSpacing: gap,
        children: [for (final p in people) SizedBox(width: width, child: _PersonCard(person: p))],
      );
    });
  }
}

class _PersonCard extends StatefulWidget {
  const _PersonCard({required this.person});

  final Map<String, dynamic> person;

  @override
  State<_PersonCard> createState() => _PersonCardState();
}

class _PersonCardState extends State<_PersonCard> {
  late String _state = '${widget.person['state'] ?? 'none'}';

  Future<void> _act(String action) async {
    final session = SessionScope.read(context);
    try {
      final data = await session.api.post('/members/${widget.person['id']}/$action/');
      if (!mounted) return;
      setState(() => _state = '${data['state'] ?? _state}');
      final message = '${data['message'] ?? ''}';
      if (message.isNotEmpty) toast(context, message);
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final p = widget.person;
    final sub = '${p['reason'] ?? ''}'.isNotEmpty
        ? '${p['reason']}'
        : ('${p['class_label'] ?? ''}'.isNotEmpty ? '${p['class_label']}' : '${p['headline'] ?? ''}');
    final Widget button = switch (_state) {
      'connected' => const _Tag('Connected'),
      'sent' => _SmallButton(label: 'Withdraw', outlined: true, onPressed: () => _act('withdraw')),
      'received' => _SmallButton(label: 'Accept', onPressed: () => _act('accept')),
      _ => _SmallButton(label: 'Connect', icon: Icons.person_add_alt_1_rounded, onPressed: () => _act('connect')),
    };
    return Container(
      padding: const EdgeInsets.fromLTRB(10, 14, 10, 12),
      decoration: BoxDecoration(
        color: Colors.white.withValues(alpha: .62),
        borderRadius: BorderRadius.circular(18),
        border: Border.all(color: Colors.white.withValues(alpha: .9)),
      ),
      child: Column(
        children: [
          PersonAvatar(person: p, size: 52),
          const SizedBox(height: 8),
          GestureDetector(
            onTap: () => openPerson(context, p, askFirst: false),
            child: Text('${p['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleSmall),
          ),
          Text(sub, maxLines: 2, overflow: TextOverflow.ellipsis, textAlign: TextAlign.center, style: Theme.of(context).textTheme.bodySmall),
          const SizedBox(height: 10),
          AnimatedSwitcher(duration: const Duration(milliseconds: 250), child: KeyedSubtree(key: ValueKey(_state), child: button)),
        ],
      ),
    );
  }
}

class _SmallButton extends StatelessWidget {
  const _SmallButton({required this.label, required this.onPressed, this.outlined = false, this.icon});

  final String label;
  final Future<void> Function() onPressed;
  final bool outlined;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 34,
      child: Theme(
        data: Theme.of(context).copyWith(
          filledButtonTheme: FilledButtonThemeData(
            style: FilledButton.styleFrom(
              minimumSize: const Size(96, 34),
              padding: const EdgeInsets.symmetric(horizontal: 12),
              textStyle: const TextStyle(fontFamily: 'Bricolage', fontSize: 12.5, fontWeight: FontWeight.w600),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
            ),
          ),
          outlinedButtonTheme: OutlinedButtonThemeData(
            style: OutlinedButton.styleFrom(
              minimumSize: const Size(96, 34),
              padding: const EdgeInsets.symmetric(horizontal: 12),
              textStyle: const TextStyle(fontFamily: 'Bricolage', fontSize: 12.5, fontWeight: FontWeight.w600),
              shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(20)),
            ),
          ),
        ),
        child: BusyButton(label: label, onPressed: onPressed, outlined: outlined, icon: icon),
      ),
    );
  }
}

class _Tag extends StatelessWidget {
  const _Tag(this.label);

  final String label;

  @override
  Widget build(BuildContext context) {
    return Container(
      height: 34,
      alignment: Alignment.center,
      padding: const EdgeInsets.symmetric(horizontal: 14),
      decoration: BoxDecoration(color: Brand.teal.withValues(alpha: .1), borderRadius: BorderRadius.circular(20)),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.check_rounded, size: 15, color: Brand.teal),
          const SizedBox(width: 5),
          Text(label, style: const TextStyle(color: Brand.teal, fontSize: 12.5, fontWeight: FontWeight.w600)),
        ],
      ),
    );
  }
}

class CampaignCard extends StatelessWidget {
  const CampaignCard({super.key, required this.campaign, required this.onGive});

  final Map<String, dynamic> campaign;
  final VoidCallback onGive;

  @override
  Widget build(BuildContext context) {
    final percent = (campaign['percent'] is num ? (campaign['percent'] as num).toDouble() : 0.0).clamp(0, 100) / 100;
    return ClipRRect(
      borderRadius: BorderRadius.circular(24),
      child: Stack(
        children: [
          Positioned.fill(child: Image.asset('assets/images/hero.jpg', fit: BoxFit.cover, alignment: const Alignment(0, -.3))),
          Positioned.fill(
            child: DecoratedBox(
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: [Brand.deep.withValues(alpha: .55), Brand.deep.withValues(alpha: .92)],
                ),
              ),
            ),
          ),
          Padding(
            padding: const EdgeInsets.all(18),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text('GIVING', style: TextStyle(color: Brand.gold, fontSize: 11, letterSpacing: 1.4, fontWeight: FontWeight.w700)),
                const SizedBox(height: 6),
                Text('${campaign['title'] ?? ''}', maxLines: 2, overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontFamily: 'Marcellus', fontSize: 20, color: Colors.white, height: 1.2)),
                const SizedBox(height: 14),
                ClipRRect(
                  borderRadius: BorderRadius.circular(8),
                  child: Container(
                    height: 8,
                    color: Colors.white.withValues(alpha: .18),
                    alignment: Alignment.centerLeft,
                    child: TweenAnimationBuilder<double>(
                      tween: Tween(begin: 0, end: percent.toDouble()),
                      duration: const Duration(milliseconds: 1200),
                      curve: Curves.easeOutCubic,
                      builder: (context, v, _) => FractionallySizedBox(
                        widthFactor: v,
                        child: Container(decoration: const BoxDecoration(gradient: LinearGradient(colors: [Brand.brass, Brand.gold]))),
                      ),
                    ),
                  ),
                ),
                const SizedBox(height: 6),
                Text('${(percent * 100).round()}% of the goal', style: TextStyle(color: Colors.white.withValues(alpha: .8), fontSize: 12.5)),
                const SizedBox(height: 14),
                Glass(
                  dark: true,
                  shadow: false,
                  radius: 14,
                  padding: EdgeInsets.zero,
                  child: InkWell(
                    onTap: onGive,
                    child: const Padding(
                      padding: EdgeInsets.symmetric(horizontal: 16, vertical: 10),
                      child: Row(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(Icons.volunteer_activism_outlined, size: 17, color: Brand.gold),
                          SizedBox(width: 8),
                          Text('Give or pledge', style: TextStyle(color: Colors.white, fontWeight: FontWeight.w600, fontSize: 13.5)),
                        ],
                      ),
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class RowsSkeleton extends StatelessWidget {
  const RowsSkeleton({super.key});

  @override
  Widget build(BuildContext context) {
    return const Column(
      children: [
        Row(children: [Skeleton(height: 46, width: 46, radius: 12), SizedBox(width: 12), Expanded(child: Skeleton(height: 14))]),
        SizedBox(height: 12),
        Row(children: [Skeleton(height: 46, width: 46, radius: 12), SizedBox(width: 12), Expanded(child: Skeleton(height: 14))]),
      ],
    );
  }
}
