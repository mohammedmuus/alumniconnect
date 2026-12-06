import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../core/glass.dart';
import '../../core/theme.dart';
import '../account/me_parts.dart';
import '../people/person_tap.dart';

/// One slide of the Home carousel.
class FeaturedSlide {
  const FeaturedSlide({required this.title, required this.icon, required this.child, required this.onSeeAll});

  final String title;
  final IconData icon;
  final Widget child;
  final VoidCallback onSeeAll;
}

/// Slides that glide on their own every few seconds: people you may know,
/// upcoming events, new jobs and open mentors. Touching it pauses the glide.
class FeaturedCarousel extends StatefulWidget {
  const FeaturedCarousel({super.key, required this.slides, this.height = 300});

  final List<FeaturedSlide> slides;
  final double height;

  @override
  State<FeaturedCarousel> createState() => _FeaturedCarouselState();
}

class _FeaturedCarouselState extends State<FeaturedCarousel> {
  static const _loop = 10000;
  late final PageController _pages = PageController(initialPage: _loop ~/ 2 - (_loop ~/ 2) % _count);
  Timer? _timer;
  int _page = 0;
  bool _held = false;

  int get _count => widget.slides.isEmpty ? 1 : widget.slides.length;

  @override
  void initState() {
    super.initState();
    _start();
  }

  @override
  void dispose() {
    _timer?.cancel();
    _pages.dispose();
    super.dispose();
  }

  void _start() {
    _timer?.cancel();
    if (widget.slides.length < 2) return;
    _timer = Timer.periodic(const Duration(seconds: 7), (_) {
      if (_held || !_pages.hasClients || !mounted) return;
      _pages.nextPage(duration: const Duration(milliseconds: 1100), curve: Curves.easeInOutCubic);
    });
  }

  @override
  Widget build(BuildContext context) {
    final slides = widget.slides;
    if (slides.isEmpty) return const SizedBox.shrink();
    return Listener(
      onPointerDown: (_) => _held = true,
      onPointerUp: (_) => _held = false,
      onPointerCancel: (_) => _held = false,
      child: Column(
        children: [
          SizedBox(
            height: widget.height,
            child: PageView.builder(
              controller: _pages,
              itemCount: slides.length < 2 ? 1 : _loop,
              onPageChanged: (i) => setState(() => _page = i % slides.length),
              itemBuilder: (context, i) {
                final s = slides[i % slides.length];
                return AnimatedBuilder(
                  animation: _pages,
                  child: _SlideCard(slide: s),
                  builder: (context, child) {
                    // Slides beside the open one sit a touch smaller and softer.
                    var d = 0.0;
                    if (_pages.hasClients && _pages.position.haveDimensions) d = ((_pages.page ?? i.toDouble()) - i).abs().clamp(0, 1).toDouble();
                    return Opacity(opacity: 1 - d * .35, child: Transform.scale(scale: 1 - d * .05, child: child));
                  },
                );
              },
            ),
          ),
          if (slides.length > 1) ...[
            const SizedBox(height: 8),
            Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                for (var i = 0; i < slides.length; i++)
                  AnimatedContainer(
                    duration: const Duration(milliseconds: 500),
                    curve: Curves.easeInOutCubic,
                    margin: const EdgeInsets.symmetric(horizontal: 3),
                    width: i == _page ? 18 : 6,
                    height: 6,
                    decoration: BoxDecoration(
                      color: i == _page ? Brand.maroon : Brand.maroon.withValues(alpha: .2),
                      borderRadius: BorderRadius.circular(3),
                    ),
                  ),
              ],
            ),
          ],
        ],
      ),
    );
  }
}

class _SlideCard extends StatelessWidget {
  const _SlideCard({required this.slide});

  final FeaturedSlide slide;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 2),
      child: Glass(
        blur: false,
        padding: const EdgeInsets.fromLTRB(16, 12, 10, 12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Container(
                  width: 30,
                  height: 30,
                  decoration: BoxDecoration(color: Brand.maroon.withValues(alpha: .09), borderRadius: BorderRadius.circular(9)),
                  child: Icon(slide.icon, size: 17, color: Brand.maroon),
                ),
                const SizedBox(width: 10),
                Expanded(child: Text(slide.title, maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.titleMedium)),
                TextButton(
                  onPressed: slide.onSeeAll,
                  style: TextButton.styleFrom(visualDensity: VisualDensity.compact, padding: const EdgeInsets.symmetric(horizontal: 8)),
                  child: const Text('See all'),
                ),
              ],
            ),
            const SizedBox(height: 8),
            Expanded(child: Padding(padding: const EdgeInsets.only(right: 6), child: slide.child)),
          ],
        ),
      ),
    );
  }
}

// ─────────────────────────────────────────────────────────────
// SLIDE CONTENT
// ─────────────────────────────────────────────────────────────

/// Two people side by side with their connect buttons.
class PeopleSlide extends StatelessWidget {
  const PeopleSlide({super.key, required this.people});

  final List<Map<String, dynamic>> people;

  @override
  Widget build(BuildContext context) {
    return SingleChildScrollView(physics: const NeverScrollableScrollPhysics(), child: PeopleGrid(people: people.take(2).toList()));
  }
}

class EventsSlide extends StatelessWidget {
  const EventsSlide({super.key, required this.events, required this.onOpen});

  /// Opens one event.

  final List<Map<String, dynamic>> events;
  final ValueChanged<Map<String, dynamic>> onOpen;

  @override
  Widget build(BuildContext context) {
    return Column(children: [for (final e in events.take(3)) EventRow(event: e, onTap: () => onOpen(e))]);
  }
}

class JobsSlide extends StatelessWidget {
  const JobsSlide({super.key, required this.jobs, required this.onOpen});

  final List<Map<String, dynamic>> jobs;
  final ValueChanged<Map<String, dynamic>> onOpen;

  @override
  Widget build(BuildContext context) {
    final tt = Theme.of(context).textTheme;
    return Column(
      children: [
        for (final j in jobs.take(3))
          Pressable(
            onTap: () => onOpen(j),
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 6),
              child: Row(
                children: [
                  ClipRRect(
                    borderRadius: BorderRadius.circular(12),
                    child: '${j['logo'] ?? ''}'.isEmpty
                        ? Container(
                            width: 46,
                            height: 46,
                            color: Brand.cream,
                            child: const Icon(Icons.work_outline_rounded, color: Brand.maroon, size: 20),
                          )
                        : Image.network('${j['logo']}', width: 46, height: 46, fit: BoxFit.cover, cacheWidth: 140,
                            errorBuilder: (_, _, _) => Container(width: 46, height: 46, color: Brand.cream)),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('${j['title'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.titleSmall),
                        Text(
                          [j['workplace'], j['location'], j['kind_label']].where((v) => '${v ?? ''}'.isNotEmpty).join('. '),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: tt.bodySmall,
                        ),
                      ],
                    ),
                  ),
                  const Icon(Icons.chevron_right_rounded, size: 20, color: Brand.grey),
                ],
              ),
            ),
          ),
      ],
    );
  }
}

class MentorsSlide extends StatelessWidget {
  const MentorsSlide({super.key, required this.mentors, required this.onOpen});

  final List<Map<String, dynamic>> mentors;
  final VoidCallback onOpen;

  @override
  Widget build(BuildContext context) {
    final tt = Theme.of(context).textTheme;
    return Column(
      children: [
        for (final m in mentors.take(3))
          Pressable(
            onTap: onOpen,
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 6),
              child: Row(
                children: [
                  PersonAvatar(person: ((m['mentor'] as Map?) ?? const {}).cast<String, dynamic>(), size: 46),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('${(m['mentor'] as Map?)?['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.titleSmall),
                        Text(
                          List<String>.from((m['topics'] as List?) ?? const []).take(3).join(', '),
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: tt.bodySmall,
                        ),
                      ],
                    ),
                  ),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                    decoration: BoxDecoration(color: Brand.teal.withValues(alpha: .1), borderRadius: BorderRadius.circular(20)),
                    child: Text('${m['mode_label'] ?? ''}', style: const TextStyle(color: Brand.teal, fontSize: 11, fontWeight: FontWeight.w600)),
                  ),
                ],
              ),
            ),
          ),
      ],
    );
  }
}
