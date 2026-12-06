import 'package:material_ui/material_ui.dart';

import '../../core/theme.dart';

/// The reactions a message can get, in the order they are offered.
const reactionKinds = ['like', 'love', 'laugh', 'celebrate', 'sad', 'thanks'];

const _reactionIcons = {
  'like': Icons.thumb_up_rounded,
  'love': Icons.favorite_rounded,
  'laugh': Icons.sentiment_very_satisfied_rounded,
  'celebrate': Icons.celebration_rounded,
  'sad': Icons.sentiment_dissatisfied_rounded,
  'thanks': Icons.volunteer_activism_rounded,
};

const _reactionColours = {
  'like': Color(0xFF2C6E8F),
  'love': Color(0xFFC0392B),
  'laugh': Color(0xFFB7862F),
  'celebrate': Color(0xFFB7862F),
  'sad': Color(0xFF5B6B7A),
  'thanks': Brand.maroon,
};

const _reactionNames = {
  'like': 'Like',
  'love': 'Love',
  'laugh': 'Laugh',
  'celebrate': 'Celebrate',
  'sad': 'Sad',
  'thanks': 'Thanks',
};

/// The reaction list after the person picks [kind]: picking the same one
/// again takes it off, picking another one changes it.
List<Map<String, dynamic>> toggleReaction(Object? current, String kind) {
  final rows = [for (final r in (current as List?) ?? const []) Map<String, dynamic>.from(r as Map)];
  final had = rows.where((r) => r['mine'] == true).map((r) => '${r['kind']}').firstOrNull;
  for (final r in rows) {
    if (r['mine'] == true) {
      r['count'] = (r['count'] as int) - 1;
      r['mine'] = false;
    }
  }
  if (had != kind) {
    final row = rows.where((r) => r['kind'] == kind).firstOrNull;
    if (row == null) {
      rows.add({'kind': kind, 'count': 1, 'mine': true});
    } else {
      row['count'] = (row['count'] as int) + 1;
      row['mine'] = true;
    }
  }
  rows.removeWhere((r) => (r['count'] as int) <= 0);
  rows.sort((a, b) => reactionKinds.indexOf('${a['kind']}').compareTo(reactionKinds.indexOf('${b['kind']}')));
  return rows;
}

/// One reaction in the long-press sheet.
class ReactionButton extends StatelessWidget {
  const ReactionButton({super.key, required this.kind, required this.on, required this.onTap});

  final String kind;
  final bool on;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final colour = _reactionColours[kind] ?? Brand.maroon;
    return Semantics(
      button: true,
      selected: on,
      label: _reactionNames[kind],
      child: InkResponse(
        onTap: onTap,
        radius: 26,
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 180),
          width: 44,
          height: 44,
          decoration: BoxDecoration(color: on ? colour.withValues(alpha: .14) : Colors.transparent, shape: BoxShape.circle),
          child: Icon(_reactionIcons[kind], color: colour, size: 24),
        ),
      ),
    );
  }
}

/// A reaction under a message, with how many people chose it.
class ReactionChip extends StatelessWidget {
  const ReactionChip({super.key, required this.reaction, required this.onTap});

  final Map<String, dynamic> reaction;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final kind = '${reaction['kind']}';
    final count = (reaction['count'] as int?) ?? 1;
    final mine = reaction['mine'] == true;
    return Semantics(
      button: true,
      label: '${_reactionNames[kind] ?? kind} $count',
      child: GestureDetector(
        onTap: onTap,
        child: TweenAnimationBuilder<double>(
          key: ValueKey('$kind$count$mine'),
          tween: Tween(begin: .85, end: 1),
          duration: const Duration(milliseconds: 200),
          curve: Curves.easeOutBack,
          builder: (context, scale, child) => Transform.scale(scale: scale, child: child),
          child: Container(
            height: 24,
            padding: const EdgeInsets.symmetric(horizontal: 7),
            decoration: BoxDecoration(
              color: mine ? const Color(0xFFF8EDEE) : Colors.white,
              borderRadius: BorderRadius.circular(12),
              border: Border.all(color: mine ? Brand.maroon : Brand.line),
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(_reactionIcons[kind], size: 13, color: _reactionColours[kind]),
                if (count > 1) ...[
                  const SizedBox(width: 3),
                  Text('$count', style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: Brand.text2)),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

const _docColours = {
  'pdf': Color(0xFFC0392B),
  'word': Color(0xFF2B5797),
  'sheet': Color(0xFF1E7145),
  'slides': Color(0xFFD35400),
};

const _docNames = {'pdf': 'PDF', 'word': 'Word', 'sheet': 'Excel', 'slides': 'PowerPoint'};

/// A document as a card: a coloured badge for its type, its name, type and
/// size, and a download button. Used in the chat and on the shared screen.
class DocCard extends StatelessWidget {
  const DocCard({super.key, required this.file, required this.onTap, this.note = '', this.wide = false});

  final Map<String, dynamic> file;
  final VoidCallback onTap;
  final String note;
  final bool wide;

  @override
  Widget build(BuildContext context) {
    final doc = '${file['doc'] ?? ''}';
    final name = '${file['name'] ?? 'File'}';
    final ext = name.contains('.') ? name.split('.').last.toUpperCase() : 'FILE';
    final label = _docNames[doc] ?? ext;
    final size = '${file['size'] ?? ''}';
    final line = [label, if (size.isNotEmpty) size].join(', ') + (note.isNotEmpty ? '. $note' : '');
    return Material(
      color: Colors.white,
      borderRadius: BorderRadius.circular(14),
      child: InkWell(
        borderRadius: BorderRadius.circular(14),
        onTap: onTap,
        child: Container(
          constraints: BoxConstraints(minWidth: wide ? double.infinity : 200, maxWidth: wide ? double.infinity : 290),
          padding: const EdgeInsets.all(10),
          decoration: BoxDecoration(borderRadius: BorderRadius.circular(14), border: Border.all(color: Brand.line)),
          child: Row(
            mainAxisSize: wide ? MainAxisSize.max : MainAxisSize.min,
            children: [
              Container(
                width: 40,
                height: 46,
                alignment: Alignment.center,
                decoration: BoxDecoration(
                  color: _docColours[doc] ?? const Color(0xFF7A8794),
                  borderRadius: const BorderRadius.only(
                    topLeft: Radius.circular(8),
                    bottomLeft: Radius.circular(8),
                    bottomRight: Radius.circular(8),
                    topRight: Radius.circular(14),
                  ),
                ),
                child: Text(ext.length > 4 ? ext.substring(0, 4) : ext,
                    style: const TextStyle(color: Colors.white, fontSize: 10.5, fontWeight: FontWeight.w800, letterSpacing: .3)),
              ),
              const SizedBox(width: 10),
              Flexible(
                fit: wide ? FlexFit.tight : FlexFit.loose,
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(name, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 13.5, fontWeight: FontWeight.w700, color: Brand.ink)),
                    const SizedBox(height: 2),
                    Text(line, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 11.5, color: Brand.muted)),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              Container(
                width: 32,
                height: 32,
                decoration: const BoxDecoration(color: Brand.cream, shape: BoxShape.circle),
                child: const Icon(Icons.download_rounded, size: 18, color: Brand.maroon),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
