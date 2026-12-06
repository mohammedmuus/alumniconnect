import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/config.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/links.dart';
import '../../core/money.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../feed/feed_widgets.dart';

/// Your ticket: the code to show at the door, as a QR code and in letters.
class TicketScreen extends StatefulWidget {
  const TicketScreen({super.key, required this.slug});

  final String slug;

  @override
  State<TicketScreen> createState() => _TicketScreenState();
}

class _TicketScreenState extends State<TicketScreen> {
  Map<String, dynamic>? _data;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final data = await SessionScope.read(context).api.get('/events/${widget.slug}/ticket/');
      if (mounted) setState(() => _data = data);
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    final tt = Theme.of(context).textTheme;
    return GlassScaffold(
      title: 'Ticket',
      body: data == null
          ? (_error != null
                ? EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not open your ticket', text: _error, action: 'Try again', onAction: _load)
                : const Center(child: CircularProgressIndicator(strokeWidth: 2)))
          : ListView(
              padding: Layout.page(context, top: 16, max: 460),
              children: [
                Builder(
                  builder: (context) {
                    final e = (data['event'] as Map?)?.cast<String, dynamic>() ?? const {};
                    final r = (data['registration'] as Map?)?.cast<String, dynamic>() ?? const {};
                    final status = '${r['payment_status'] ?? 'none'}';
                    return Glass(
                      tint: .9,
                      child: Column(
                        children: [
                          Text('${e['title'] ?? ''}', textAlign: TextAlign.center, style: tt.titleLarge),
                          const SizedBox(height: 4),
                          Text(
                            [whenLabel('${e['starts_at']}'), '${e['place'] ?? ''}'].where((v) => v.isNotEmpty).join('. '),
                            textAlign: TextAlign.center,
                            style: tt.bodySmall,
                          ),
                          const SizedBox(height: 18),
                          ClipRRect(
                            borderRadius: BorderRadius.circular(16),
                            child: Container(
                              color: Colors.white,
                              width: 230,
                              height: 230,
                              padding: const EdgeInsets.all(8),
                              child: AuthImage(url: '${AppConfig.api}/events/${widget.slug}/ticket.png', fit: BoxFit.contain),
                            ),
                          ),
                          const SizedBox(height: 14),
                          SelectableText('${r['ticket_code'] ?? ''}', style: const TextStyle(fontFamily: 'Marcellus', fontSize: 26, letterSpacing: 2)),
                          const SizedBox(height: 14),
                          const Divider(),
                          _line('Name', '${r['name'] ?? ''}'),
                          _line('Places', '${r['people'] ?? 1}'),
                          if (((r['amount'] as num?) ?? 0) > 0) _line('Payment', status == 'paid' ? '${tsh(r['amount'])} paid' : '${tsh(r['amount'])} waiting'),
                          if ('${r['status'] ?? ''}'.isNotEmpty) _line('Status', '${r['status']}'),
                        ],
                      ),
                    );
                  },
                ),
                const SizedBox(height: 14),
                OutlinedButton.icon(
                  onPressed: () => openPortalFile(context, '/portal/events/${widget.slug}/calendar.ics'),
                  icon: const Icon(Icons.calendar_month_outlined, size: 18),
                  label: const Text('Add to calendar'),
                ),
                const SizedBox(height: 8),
                TextButton.icon(
                  onPressed: () => openPortalFile(context, '/portal/events/${widget.slug}/ticket.png'),
                  icon: const Icon(Icons.download_rounded, size: 18),
                  label: const Text('Save the QR code'),
                ),
                const SizedBox(height: 6),
                Text(
                  'Show this code at the door.',
                  textAlign: TextAlign.center,
                  style: tt.bodySmall?.copyWith(color: Brand.muted),
                ),
              ],
            ),
    );
  }

  Widget _line(String label, String value) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 4),
    child: Row(
      children: [
        Text(label, style: Theme.of(context).textTheme.bodySmall),
        const SizedBox(width: 12),
        Expanded(
          child: Text(
            value,
            textAlign: TextAlign.right,
            style: const TextStyle(fontWeight: FontWeight.w600),
          ),
        ),
      ],
    ),
  );
}
