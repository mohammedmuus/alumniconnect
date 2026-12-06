import 'package:material_ui/material_ui.dart';

import '../../core/glass.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import 'profile_screen.dart';

/// Tapping someone's photo asks whether to look at the photo or open their
/// profile. With no photo it goes straight to the profile.
Future<void> openPerson(BuildContext context, Map<String, dynamic> person, {bool askFirst = true}) async {
  final id = '${person['id'] ?? ''}';
  if (id.isEmpty) return;
  final photo = '${person['photo'] ?? ''}';
  var choice = 'profile';
  if (askFirst && photo.isNotEmpty) {
    final picked = await showModalBottomSheet<String>(
      context: context,
      backgroundColor: Colors.transparent,
      builder: (context) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Glass(
            tint: .82,
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(18, 8, 18, 6),
                  child: Row(
                    children: [
                      Avatar(photo: photo, initials: '${person['initials'] ?? ''}', size: 36),
                      const SizedBox(width: 10),
                      Expanded(child: Text('${person['name'] ?? ''}', maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontWeight: FontWeight.w600))),
                    ],
                  ),
                ),
                ListTile(
                  leading: const Icon(Icons.image_outlined, color: Brand.maroon, size: 20),
                  title: const Text('View photo'),
                  onTap: () => Navigator.pop(context, 'photo'),
                ),
                ListTile(
                  leading: const Icon(Icons.person_outline_rounded, color: Brand.maroon, size: 20),
                  title: const Text('View profile'),
                  onTap: () => Navigator.pop(context, 'profile'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
    if (picked == null) return;
    choice = picked;
  }
  if (!context.mounted) return;
  if (choice == 'photo') {
    await Navigator.of(context).push(GlassRoute(builder: (_) => PublicPhoto(url: '${person['photo_full'] ?? ''}'.isNotEmpty ? '${person['photo_full']}' : photo, name: '${person['name'] ?? ''}')));
  } else {
    await Navigator.of(context).push(GlassRoute(builder: (_) => ProfileScreen(id: id)));
  }
}

/// A photo that is tappable the same way everywhere in the app.
class PersonAvatar extends StatelessWidget {
  const PersonAvatar({super.key, required this.person, this.size = 44, this.askFirst = true});

  final Map<String, dynamic> person;
  final double size;
  final bool askFirst;

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: () => openPerson(context, person, askFirst: askFirst),
      child: Avatar(photo: '${person['photo'] ?? ''}', initials: '${person['initials'] ?? ''}', size: size),
    );
  }
}

/// A profile photo full screen, with pinch to zoom, as in other apps.
class PublicPhoto extends StatelessWidget {
  const PublicPhoto({super.key, required this.url, this.name = ''});

  final String url;
  final String name;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.black,
      appBar: AppBar(backgroundColor: Colors.black, foregroundColor: Colors.white, title: Text(name, style: const TextStyle(color: Colors.white, fontSize: 16))),
      body: Center(
        child: InteractiveViewer(
          maxScale: 4,
          child: Image.network(url, fit: BoxFit.contain, errorBuilder: (_, _, _) => const Icon(Icons.image_not_supported_outlined, color: Colors.white54, size: 40)),
        ),
      ),
    );
  }
}
