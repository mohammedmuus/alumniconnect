import 'package:material_ui/material_ui.dart';

import '../../core/config.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/links.dart';
import '../../core/theme.dart';
import '../feed/feed_widgets.dart';

/// Your member ID card, the same card the portal gives you.
class IdCardScreen extends StatelessWidget {
  const IdCardScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return GlassScaffold(
      title: 'ID card',
      body: ListView(
        padding: Layout.page(context, top: 16, max: 520),
        children: [
          ClipRRect(
            borderRadius: BorderRadius.circular(18),
            child: AspectRatio(
              aspectRatio: 1.586,
              child: ColoredBox(color: Colors.white, child: AuthImage(url: '${AppConfig.api}/me/card.png', fit: BoxFit.contain)),
            ),
          ),
          const SizedBox(height: 16),
          FilledButton.icon(
            onPressed: () => openPortalFile(context, '/portal/profile/card.pdf'),
            icon: const Icon(Icons.picture_as_pdf_outlined, size: 18),
            label: const Text('Download as PDF'),
          ),
          const SizedBox(height: 8),
          OutlinedButton.icon(
            onPressed: () => openPortalFile(context, '/portal/profile/card.png'),
            icon: const Icon(Icons.image_outlined, size: 18),
            label: const Text('Save as a picture'),
          ),
          const SizedBox(height: 10),
          Text('Show it at alumni events and partner offers.', textAlign: TextAlign.center, style: Theme.of(context).textTheme.bodySmall?.copyWith(color: Brand.muted)),
        ],
      ),
    );
  }
}
