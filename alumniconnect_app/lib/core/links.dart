import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import 'api.dart';
import 'session.dart';
import 'widgets.dart';

/// Opens a portal file, such as a PDF or a shared document, in the browser
/// through a five minute, single use link. The file never sits in the app.
Future<void> openPortalFile(BuildContext context, String portalPath) async {
  try {
    final data = await SessionScope.read(context).api.post('/downloads/', body: {'path': portalPath});
    final link = '${data['url'] ?? ''}';
    if (link.isEmpty) return;
    final opened = await launchUrl(Uri.parse(link), mode: LaunchMode.externalApplication);
    if (!opened && context.mounted) toast(context, 'The file could not be opened.');
  } on ApiError catch (e) {
    if (context.mounted) toast(context, e.message);
  }
}
