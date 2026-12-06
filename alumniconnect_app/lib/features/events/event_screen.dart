import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/links.dart';
import '../../core/money.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../feed/feed_widgets.dart';
import '../people/person_tap.dart';
import '../work/eventdesk_screen.dart';
import 'event_form.dart';
import 'event_people.dart';
import 'events_tab.dart';
import 'payment.dart';
import 'ticket_screen.dart';

/// One event: the details, who is going, and registering. Paid events
/// send a mobile money prompt to the phone, or show how to pay the
/// organiser directly.
class EventScreen extends StatefulWidget {
  const EventScreen({super.key, required this.slug});

  final String slug;

  @override
  State<EventScreen> createState() => _EventScreenState();
}

class _EventScreenState extends State<EventScreen> {
  Map<String, dynamic>? _data;
  String? _error;
  int _people = 1;
  final _phone = TextEditingController();
  final _reference = TextEditingController();
  String? _network;
  bool _paySelcom = false;
  String? _phoneError;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  @override
  void dispose() {
    _phone.dispose();
    _reference.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final data = await SessionScope.read(context).api.get('/events/${widget.slug}/');
      if (!mounted) return;
      final reg = (data['registration'] as Map?)?.cast<String, dynamic>();
      setState(() {
        _data = data;
        _error = null;
        if (reg != null && _reference.text.isEmpty) _reference.text = '${reg['reference'] ?? ''}';
      });
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  Map<String, dynamic> get _event => (_data?['event'] as Map?)?.cast<String, dynamic>() ?? const {};

  bool get _selcomOnly => _data?['selcom_on'] == true && _data?['mobile_on'] != true;
  bool get _useSelcom => _selcomOnly || (_paySelcom && _data?['selcom_on'] == true);

  Map<String, dynamic> _payFields() => _useSelcom ? {'pay_by': 'selcom'} : {'pay_by': 'mobile', 'phone': _phone.text.trim(), 'provider': _network};

  /// Pays an entry fee due at or after the event.
  Future<void> _payLater() async {
    if (!_useSelcom && _network == null) {
      toast(context, 'Choose your mobile money network.');
      return;
    }
    try {
      final data = await SessionScope.read(context).api.post('/events/${widget.slug}/pay/', body: _payFields());
      if (!mounted) return;
      final payment = (data['payment'] as Map?)?.cast<String, dynamic>();
      if (payment != null) {
        final result = await waitForPayment(context, payment);
        if (!mounted) return;
        if (result == 'paid') toast(context, 'Payment received. Your receipt is in your email.');
      }
      await _load();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _register() async {
    final e = _event;
    final paysHere = e['payment_mode'] == 'azampay' && e['pay_when'] == 'before';
    setState(() => _phoneError = null);
    if (paysHere && !_useSelcom && _network == null) {
      toast(context, 'Choose your mobile money network.');
      return;
    }
    // A free event shows you as going at once; the ticket arrives with the refresh.
    final before = _data;
    final free = !paysHere && ((e['fee'] as num?) ?? 0) == 0;
    if (free && before != null) {
      setState(
        () => _data = {
          ...before,
          'state': 'going',
          'event': {...e, 'going': ((e['going'] as num?) ?? 0) + 1},
        },
      );
    }
    try {
      final data = await SessionScope.read(context).api.post('/events/${widget.slug}/register/', body: {'people': _people, if (paysHere) ..._payFields()});
      if (!mounted) return;
      final payment = (data['payment'] as Map?)?.cast<String, dynamic>();
      if (payment != null) {
        final result = await waitForPayment(context, payment);
        if (!mounted) return;
        if (result == 'paid') toast(context, 'You are registered. Your ticket is ready.');
      } else {
        toast(context, '${data['message'] ?? 'You are registered.'}');
      }
      await _load();
    } on ApiError catch (e) {
      if (!mounted) return;
      if (free && before != null) setState(() => _data = before);
      if (e.message.contains('mobile money number')) setState(() => _phoneError = e.message);
      toast(context, e.message);
    }
  }

  Future<void> _checkPayment() async {
    final payment = Map<String, dynamic>.from((_data?['payment'] as Map?) ?? const {});
    final reg = (_data?['registration'] as Map?)?.cast<String, dynamic>() ?? const {};
    payment['amount'] = reg['amount'];
    await waitForPayment(context, payment);
    if (mounted) await _load();
  }

  Future<void> _sendReference() async {
    try {
      final data = await SessionScope.read(context).api.post('/events/${widget.slug}/reference/', body: {'reference': _reference.text.trim()});
      if (!mounted) return;
      toast(context, '${data['message'] ?? 'Saved.'}');
      await _load();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<bool> _confirm(String title, String text, String yes, {bool danger = false}) async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(title),
        content: Text(text),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Keep')),
          FilledButton(
            style: danger ? FilledButton.styleFrom(backgroundColor: Brand.red) : null,
            onPressed: () => Navigator.pop(context, true),
            child: Text(yes),
          ),
        ],
      ),
    );
    return ok == true;
  }

  Future<void> _unregister() async {
    if (!await _confirm('Cancel your registration?', 'Your place goes back to the event.', 'Cancel registration')) return;
    if (!mounted) return;
    try {
      final data = await SessionScope.read(context).api.post('/events/${widget.slug}/unregister/');
      if (!mounted) return;
      toast(context, '${data['message'] ?? ''}');
      await _load();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _cancelEvent() async {
    if (!await _confirm('Cancel this event?', 'Everyone registered will be told.', 'Cancel event', danger: true)) return;
    if (!mounted) return;
    try {
      final data = await SessionScope.read(context).api.post('/events/${widget.slug}/cancel/');
      if (!mounted) return;
      toast(context, '${data['message'] ?? ''}');
      await _load();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _deleteEvent() async {
    if (!await _confirm('Delete ${_event['title']}?', 'This cannot be undone.', 'Delete', danger: true)) return;
    if (!mounted) return;
    try {
      final data = await SessionScope.read(context).api.delete('/events/${widget.slug}/delete/');
      if (!mounted) return;
      toast(context, '${data['message'] ?? ''}');
      Navigator.of(context).pop();
    } on ApiError catch (e) {
      if (mounted) toast(context, e.message);
    }
  }

  Future<void> _edit() async {
    final saved = await Navigator.of(context).push<bool>(
      GlassRoute(
        builder: (_) => EventForm(event: _event, payout: (_data?['payout'] as Map?)?.cast<String, dynamic>()),
      ),
    );
    if (saved == true && mounted) await _load();
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    final e = _event;
    return GlassScaffold(
      title: data == null ? 'Event' : '${e['title'] ?? ''}',
      actions: [
        if ('${e['share_url'] ?? ''}'.isNotEmpty)
          IconButton(
            tooltip: 'Copy link',
            onPressed: () {
              Clipboard.setData(ClipboardData(text: '${e['share_url']}'));
              toast(context, 'Link copied.');
            },
            icon: const Icon(Icons.link_rounded, color: Brand.maroon),
          ),
      ],
      body: data == null
          ? (_error != null
                ? EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not open the event', text: _error, action: 'Try again', onAction: _load)
                : ListView(
                    padding: Layout.page(context, top: 12),
                    children: const [
                      Skeleton(height: 190, radius: 22),
                      SizedBox(height: 12),
                      Skeleton(height: 120, radius: 22),
                      SizedBox(height: 12),
                      Skeleton(height: 160, radius: 22),
                    ],
                  ))
          : RefreshIndicator(
              color: Brand.maroon,
              onRefresh: _load,
              child: ListView(
                padding: Layout.page(context, top: 12, bottom: MediaQuery.paddingOf(context).bottom + 28),
                children: [
                  _Hero(event: e),
                  const SizedBox(height: 12),
                  _Facts(event: e),
                  if ('${e['description'] ?? ''}'.isNotEmpty) ...[
                    const SizedBox(height: 12),
                    Glass(blur: false, child: RichBody(body: {'raw': '${e['description']}'})),
                  ],
                  if (((data['friend_count'] as int?) ?? 0) > 0) ...[
                    const SizedBox(height: 12),
                    _Friends(
                      people: [for (final p in (data['friends'] as List?) ?? const []) Map<String, dynamic>.from(p as Map)],
                      count: data['friend_count'] as int,
                    ),
                  ],
                  const SizedBox(height: 12),
                  _entry(data, e),
                  if (data['mine'] == true) ...[const SizedBox(height: 12), _owner(e)],
                ],
              ),
            ),
    );
  }

  Widget _entry(Map<String, dynamic> data, Map<String, dynamic> e) {
    final tt = Theme.of(context).textTheme;
    final state = '${data['state'] ?? 'open'}';
    final reg = (data['registration'] as Map?)?.cast<String, dynamic>();
    final fee = (e['fee'] as num?) ?? 0;
    final mode = '${e['payment_mode'] ?? 'free'}';
    final organiser = (e['organiser'] as Map?)?.cast<String, dynamic>();
    final children = <Widget>[
      Row(
        children: [
          Text('Entry', style: tt.bodySmall),
          const Spacer(),
          Text(fee > 0 ? tsh(fee) : 'No charge', style: tt.titleMedium),
        ],
      ),
      const SizedBox(height: 12),
    ];
    switch (state) {
      case 'going':
        final pending = reg?['payment_status'] == 'pending';
        children.addAll([
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(color: Brand.teal.withValues(alpha: .1), borderRadius: BorderRadius.circular(14)),
            child: Row(
              children: [
                const Icon(Icons.check_circle_rounded, color: Brand.teal, size: 20),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    pending ? 'Registered. Payment pending' : 'You are going',
                    style: const TextStyle(fontWeight: FontWeight.w600, color: Brand.teal),
                  ),
                ),
              ],
            ),
          ),
          if (data['pay_later'] == true) ...[
            const SizedBox(height: 10),
            if (data['pay_open'] == true) ...[
              PayByChoice(
                selcom: _useSelcom,
                mobileOn: data['mobile_on'] == true,
                selcomOn: data['selcom_on'] == true,
                onChanged: (v) => setState(() => _paySelcom = v),
              ),
              if (!_useSelcom) ...[
                const SizedBox(height: 12),
                MobileMoneyFields(phone: _phone, networks: Network.from(data['providers']), network: _network, onNetwork: (v) => setState(() => _network = v)),
              ],
              const SizedBox(height: 10),
              BusyButton(label: 'Pay ${tsh(reg?['amount'])}', icon: Icons.payments_outlined, onPressed: _payLater),
            ] else
              Text(
                'Pay ${tsh(reg?['amount'])} through Alumni Connect ${e['pay_when'] == 'during' ? 'at the event' : 'after the event'}. The pay button opens on the day.',
                style: tt.bodyMedium,
              ),
          ],
          if (mode == 'organiser' && reg?['payment_status'] != 'paid' && organiser != null) ...[
            const SizedBox(height: 10),
            Text(
              'Pay ${tsh(reg?['amount'])} to ${organiser['name']}, ${organiser['network']} ${organiser['number']}${e['pay_when'] == 'after' ? ', at or after the event' : ''}.',
              style: tt.bodyMedium,
            ),
            if (e['pay_when'] == 'before') ...[
              const SizedBox(height: 10),
              AppField(controller: _reference, label: 'Payment reference', hint: 'From your payment message', maxLength: 60),
              const SizedBox(height: 8),
              BusyButton(label: '${reg?['reference'] ?? ''}'.isEmpty ? 'I have paid' : 'Update reference', outlined: true, onPressed: _sendReference),
            ],
          ],
          const SizedBox(height: 12),
          BusyButton(
            label: 'See ticket',
            icon: Icons.confirmation_number_outlined,
            onPressed: () async {
              Navigator.of(context).push(GlassRoute(builder: (_) => TicketScreen(slug: widget.slug)));
            },
          ),
          if ('${e['online_link'] ?? ''}'.isNotEmpty) ...[
            const SizedBox(height: 6),
            TextButton.icon(
              onPressed: () => launchUrl(Uri.parse('${e['online_link']}'), mode: LaunchMode.externalApplication),
              icon: const Icon(Icons.videocam_outlined, size: 18),
              label: const Text('Join online'),
            ),
          ],
          const SizedBox(height: 6),
          TextButton.icon(
            onPressed: () => openPortalFile(context, '${data['calendar']}'),
            icon: const Icon(Icons.calendar_month_outlined, size: 18),
            label: const Text('Add to calendar'),
          ),
          if (reg?['payment_status'] == 'none' || (reg?['payment_status'] == 'pending' && '${reg?['reference'] ?? ''}'.isEmpty && mode != 'azampay'))
            TextButton(
              onPressed: _unregister,
              child: const Text('Cancel registration', style: TextStyle(color: Brand.red)),
            ),
        ]);
      case 'paying':
        children.addAll([
          Text('Your payment is in progress.', textAlign: TextAlign.center, style: tt.bodyMedium),
          const SizedBox(height: 10),
          BusyButton(label: 'Check payment', onPressed: _checkPayment),
        ]);
      case 'closed':
        children.add(
          Text(
            '${data['closed'] ?? ''}',
            textAlign: TextAlign.center,
            style: tt.bodyMedium?.copyWith(color: Brand.muted),
          ),
        );
      default:
        final retry = state == 'retry';
        final providers = Network.from(data['providers']);
        children.addAll([
          if (!retry)
            DropdownButtonFormField<int>(
              initialValue: _people,
              decoration: const InputDecoration(labelText: 'Places'),
              items: [for (var n = 1; n <= 5; n++) DropdownMenuItem(value: n, child: Text(n == 1 ? '1 person' : '$n people'))],
              onChanged: (v) => setState(() => _people = v ?? 1),
            ),
          if (mode == 'azampay' && e['pay_when'] == 'before') ...[
            const SizedBox(height: 12),
            PayByChoice(
              selcom: _useSelcom,
              mobileOn: data['mobile_on'] == true,
              selcomOn: data['selcom_on'] == true,
              onChanged: (v) => setState(() => _paySelcom = v),
            ),
            if (!_useSelcom) ...[
              const SizedBox(height: 12),
              MobileMoneyFields(phone: _phone, networks: providers, network: _network, onNetwork: (v) => setState(() => _network = v), phoneError: _phoneError),
            ],
          ],
          const SizedBox(height: 14),
          BusyButton(label: retry ? 'Try paying again' : 'Register', onPressed: _register),
          const SizedBox(height: 8),
          Text(
            switch (mode) {
              'azampay' when e['pay_when'] != 'before' => 'You pay ${e['pay_when'] == 'during' ? 'at' : 'after'} the event, through Alumni Connect.',
              'azampay' => _useSelcom ? 'You pay on Selcom\'s secure page.' : 'A payment request goes to your phone.',
              'organiser' => 'You pay the organiser ${e['pay_when'] == 'before' ? 'before' : 'at or after'} the event.',
              _ => 'Add it to your calendar after you register.',
            },
            textAlign: TextAlign.center,
            style: tt.bodySmall,
          ),
        ]);
    }
    return Glass(
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: children),
    );
  }

  Widget _owner(Map<String, dynamic> e) {
    final status = '${e['status'] ?? ''}';
    return Glass(
      padding: const EdgeInsets.symmetric(vertical: 6),
      child: Column(
        children: [
          ListTile(
            leading: const Icon(Icons.flag_outlined, color: Brand.maroon),
            title: const Text('Manage'),
            subtitle: Text(status == 'published' ? 'Registrations and money' : eventStatusLabel(status)),
            onTap: () => Navigator.of(context).push(GlassRoute(builder: (_) => EventDeskEventScreen(slug: widget.slug))),
          ),
          ListTile(
            leading: const Icon(Icons.people_outline_rounded, color: Brand.maroon),
            title: const Text('People registered'),
            onTap: () => Navigator.of(context).push(GlassRoute(builder: (_) => EventPeopleScreen(slug: widget.slug))),
          ),
          if (status != 'cancelled') ...[
            ListTile(
              leading: const Icon(Icons.edit_outlined, color: Brand.maroon),
              title: const Text('Edit'),
              onTap: _edit,
            ),
            ListTile(
              leading: const Icon(Icons.event_busy_outlined, color: Brand.red),
              title: const Text('Cancel event'),
              onTap: _cancelEvent,
            ),
          ],
          if (((e['going'] as num?) ?? 0) == 0)
            ListTile(
              leading: const Icon(Icons.delete_outline_rounded, color: Brand.red),
              title: const Text('Delete'),
              onTap: _deleteEvent,
            ),
          if ('${e['review_note'] ?? ''}'.isNotEmpty) Padding(padding: const EdgeInsets.fromLTRB(16, 4, 16, 10), child: Notice('${e['review_note']}')),
        ],
      ),
    );
  }
}

class _Hero extends StatelessWidget {
  const _Hero({required this.event});

  final Map<String, dynamic> event;

  @override
  Widget build(BuildContext context) {
    final cover = '${event['cover'] ?? ''}';
    final colour = eventColour('${event['colour'] ?? ''}');
    return ClipRRect(
      borderRadius: BorderRadius.circular(22),
      child: AspectRatio(
        aspectRatio: 16 / 9,
        child: Stack(
          fit: StackFit.expand,
          children: [
            if (cover.isNotEmpty)
              Image.network(
                cover,
                fit: BoxFit.cover,
                cacheWidth: (MediaQuery.sizeOf(context).width * MediaQuery.devicePixelRatioOf(context)).round(),
                errorBuilder: (_, _, _) => ColoredBox(color: colour),
              )
            else
              DecoratedBox(
                decoration: BoxDecoration(
                  gradient: LinearGradient(colors: [colour, Brand.deep], begin: Alignment.topLeft, end: Alignment.bottomRight),
                ),
              ),
            const DecoratedBox(
              decoration: BoxDecoration(
                gradient: LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: [Colors.transparent, Color(0xB3000000)]),
              ),
            ),
            Positioned(
              left: 16,
              right: 16,
              bottom: 14,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if ('${event['type'] ?? ''}'.isNotEmpty)
                    Text(
                      '${event['type']}'.toUpperCase(),
                      style: const TextStyle(color: Brand.gold, fontSize: 11, fontWeight: FontWeight.w700, letterSpacing: .8),
                    ),
                  Text(
                    '${event['title'] ?? ''}',
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(fontFamily: 'Marcellus', fontSize: 22, color: Colors.white),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Facts extends StatelessWidget {
  const _Facts({required this.event});

  final Map<String, dynamic> event;

  @override
  Widget build(BuildContext context) {
    final e = event;
    final left = e['places_left'];
    Widget row(IconData icon, String text) => Padding(
      padding: const EdgeInsets.symmetric(vertical: 5),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: 18, color: Brand.maroon),
          const SizedBox(width: 10),
          Expanded(child: Text(text, style: Theme.of(context).textTheme.bodyMedium)),
        ],
      ),
    );
    return Glass(
      blur: false,
      child: Column(
        children: [
          row(
            Icons.schedule_rounded,
            [whenLabel('${e['starts_at']}'), if ('${e['ends_at'] ?? ''}'.isNotEmpty && e['ends_at'] != null) 'to ${whenLabel('${e['ends_at']}')}'].join(' '),
          ),
          if ('${e['place'] ?? ''}'.isNotEmpty) row(Icons.place_outlined, '${e['place']}'),
          row(Icons.people_outline_rounded, '${e['going'] ?? 0} going${left is int ? '. $left place${left == 1 ? '' : 's'} left' : ''}'),
          if ('${e['online_link'] ?? ''}'.isNotEmpty) row(Icons.videocam_outlined, 'Online link shared with people registered'),
        ],
      ),
    );
  }
}

class _Friends extends StatelessWidget {
  const _Friends({required this.people, required this.count});

  final List<Map<String, dynamic>> people;
  final int count;

  @override
  Widget build(BuildContext context) {
    return Glass(
      blur: false,
      padding: const EdgeInsets.all(12),
      child: Row(
        children: [
          for (final p in people.take(3))
            Padding(
              padding: const EdgeInsets.only(right: 4),
              child: PersonAvatar(person: p, size: 30),
            ),
          const SizedBox(width: 8),
          Expanded(child: Text('$count of your connections ${count == 1 ? 'is' : 'are'} going', style: Theme.of(context).textTheme.bodySmall)),
        ],
      ),
    );
  }
}
