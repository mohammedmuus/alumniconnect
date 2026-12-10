import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/api.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/money.dart';
import '../../core/paging.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';
import '../events/payment.dart';
import '../feed/feed_widgets.dart';

/// Giving, as on the portal: campaigns, giving now by mobile money,
/// pledging now and paying later, and what you have pledged and given.
class GivingScreen extends StatefulWidget {
  const GivingScreen({super.key, this.view = 'campaigns'});

  final String view;

  @override
  State<GivingScreen> createState() => _GivingScreenState();
}

class _GivingScreenState extends State<GivingScreen> {
  late String _view = widget.view;
  String _q = '';
  Map<String, dynamic>? _details;
  late final Pager<Map<String, dynamic>> _campaigns = Pager((page) async {
    final data = await SessionScope.read(context).api.get('/giving/', query: {if (_q.isNotEmpty) 'q': _q});
    return ([for (final c in (data['campaigns'] as List?) ?? const []) Map<String, dynamic>.from(c as Map)], false);
  });
  late final Pager<Map<String, dynamic>> _pledges = _mine('pledges');
  late final Pager<Map<String, dynamic>> _gifts = _mine('gifts');

  Pager<Map<String, dynamic>> _mine(String kind) => Pager((page) async {
    final data = await SessionScope.read(context).api.get('/giving/mine/', query: {'kind': kind, 'page': '$page', if (_q.isNotEmpty) 'q': _q});
    if (mounted) setState(() => _details = data);
    return ([for (final r in (data[kind] as List?) ?? const []) Map<String, dynamic>.from(r as Map)], data['has_more'] == true);
  });

  Pager<Map<String, dynamic>> get _current => switch (_view) {
    'pledges' => _pledges,
    'gifts' => _gifts,
    _ => _campaigns,
  };

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _current.reload());
  }

  @override
  void dispose() {
    _campaigns.dispose();
    _pledges.dispose();
    _gifts.dispose();
    super.dispose();
  }

  void _show(String v) {
    setState(() => _view = v);
    if (_current.items == null && !_current.busy) _current.reload();
  }

  @override
  Widget build(BuildContext context) {
    final pad = Layout.page(context, top: 0, bottom: 0);
    final tt = Theme.of(context).textTheme;
    return GlassScaffold(
      title: 'Giving',
      body: Column(
        children: [
          Padding(
            padding: pad.copyWith(top: 10, bottom: 4),
            child: Segments(
              value: _view,
              onChanged: _show,
              items: const [('campaigns', 'Campaigns', 0), ('pledges', 'My pledges', 0), ('gifts', 'My gifts', 0)],
            ),
          ),
          Padding(
            padding: pad.copyWith(top: 8, bottom: 2),
            child: ListSearch(
              hint: 'Search campaigns or pledge IDs',
              initial: _q,
              onSearch: (q) {
                _q = q;
                for (final p in [_campaigns, _pledges, _gifts]) {
                  if (p != _current) p.clear();
                }
                _current.reload();
              },
            ),
          ),
          Expanded(
            child: switch (_view) {
              'pledges' => PagedList<Map<String, dynamic>>(
                key: const ValueKey('pledges'),
                pager: _pledges,
                gap: 8,
                errorTitle: 'Could not load your pledges',
                empty: const Glass(
                  child: EmptyState(icon: Icons.volunteer_activism_outlined, title: 'No pledges yet', text: 'Pledge now and pay later from any campaign.'),
                ),
                itemBuilder: (context, p, i) => Pressable(
                  onTap: () => showHowToPay(context, p, _details ?? const {}),
                  child: Glass(
                    blur: false,
                    padding: const EdgeInsets.all(14),
                    child: Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text('${p['campaign']}', maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.titleSmall),
                              Text(
                                '${p['reference']}. ${dateLabel('${p['created_at']}')}. ${p['channel_label']}',
                                maxLines: 2,
                                overflow: TextOverflow.ellipsis,
                                style: tt.bodySmall,
                              ),
                            ],
                          ),
                        ),
                        const SizedBox(width: 8),
                        Column(
                          crossAxisAlignment: CrossAxisAlignment.end,
                          children: [
                            Text(tsh(p['amount']), style: const TextStyle(fontWeight: FontWeight.w700)),
                            StatusPill(
                              '${p['status_label']}',
                              color: p['status'] == 'received'
                                  ? Brand.teal
                                  : p['status'] == 'cancelled'
                                  ? Brand.red
                                  : Brand.brass,
                            ),
                          ],
                        ),
                      ],
                    ),
                  ),
                ),
              ),
              'gifts' => PagedList<Map<String, dynamic>>(
                key: const ValueKey('gifts'),
                pager: _gifts,
                gap: 8,
                errorTitle: 'Could not load your gifts',
                empty: const Glass(
                  child: EmptyState(icon: Icons.favorite_border_rounded, title: 'No gifts yet', text: 'Gifts you make by mobile money show here.'),
                ),
                itemBuilder: (context, g, i) => Glass(
                  blur: false,
                  padding: const EdgeInsets.all(14),
                  child: Row(
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('${g['campaign']}', maxLines: 1, overflow: TextOverflow.ellipsis, style: tt.titleSmall),
                            Text('${g['reference']}. ${dateLabel('${g['paid_at']}')}', style: tt.bodySmall),
                          ],
                        ),
                      ),
                      Text(tsh(g['amount']), style: const TextStyle(fontWeight: FontWeight.w700)),
                    ],
                  ),
                ),
              ),
              _ => PagedList<Map<String, dynamic>>(
                key: const ValueKey('campaigns'),
                pager: _campaigns,
                skeletonHeight: 220,
                errorTitle: 'Could not load campaigns',
                empty: const Glass(
                  child: EmptyState(icon: Icons.volunteer_activism_outlined, title: 'No campaigns right now', text: 'New campaigns show here.'),
                ),
                itemBuilder: (context, c, i) => Pressable(
                  onTap: () async {
                    await Navigator.of(context).push(GlassRoute(builder: (_) => CampaignScreen(slug: '${c['slug']}')));
                    if (mounted) await _campaigns.reload();
                  },
                  child: CampaignTile(campaign: c),
                ),
              ),
            },
          ),
        ],
      ),
    );
  }
}

class CampaignTile extends StatelessWidget {
  const CampaignTile({super.key, required this.campaign, this.full = false});

  final Map<String, dynamic> campaign;
  final bool full;

  @override
  Widget build(BuildContext context) {
    final c = campaign;
    final cover = '${c['cover'] ?? ''}';
    final percent = ((c['percent'] as num?) ?? 0).clamp(0, 100) / 100;
    final tt = Theme.of(context).textTheme;
    return Glass(
      blur: false,
      padding: EdgeInsets.zero,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (cover.isNotEmpty)
            ClipRRect(
              borderRadius: const BorderRadius.vertical(top: Radius.circular(22)),
              child: AspectRatio(
                aspectRatio: 16 / 9,
                child: Image.network(
                  cover,
                  fit: BoxFit.cover,
                  cacheWidth: (MediaQuery.sizeOf(context).width * MediaQuery.devicePixelRatioOf(context)).round(),
                  errorBuilder: (_, _, _) => const ColoredBox(color: Brand.cream),
                ),
              ),
            ),
          Padding(
            padding: const EdgeInsets.all(14),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('${c['title']}', style: tt.titleMedium),
                if ('${c['summary'] ?? ''}'.isNotEmpty) ...[
                  const SizedBox(height: 4),
                  Text('${c['summary']}', maxLines: full ? null : 2, overflow: full ? null : TextOverflow.ellipsis, style: tt.bodySmall),
                ],
                const SizedBox(height: 10),
                ClipRRect(
                  borderRadius: BorderRadius.circular(4),
                  child: LinearProgressIndicator(value: percent.toDouble(), minHeight: 6, color: Brand.maroon, backgroundColor: Brand.line),
                ),
                const SizedBox(height: 6),
                Row(
                  children: [
                    Expanded(
                      child: Text('${tsh(c['raised'])} of ${tsh(c['goal'])}', style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13)),
                    ),
                    Text('${c['givers'] ?? 0} giving', style: tt.bodySmall),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// One campaign with giving now and pledging.
class CampaignScreen extends StatefulWidget {
  const CampaignScreen({super.key, required this.slug});

  final String slug;

  @override
  State<CampaignScreen> createState() => _CampaignScreenState();
}

class _CampaignScreenState extends State<CampaignScreen> {
  Map<String, dynamic>? _data;
  String? _error;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _load());
  }

  Future<void> _load() async {
    try {
      final data = await SessionScope.read(context).api.get('/giving/${widget.slug}/');
      if (mounted) setState(() => _data = data);
    } on ApiError catch (e) {
      if (mounted) setState(() => _error = e.message);
    }
  }

  /// Giving now happens on the payment page of the website, in the browser.
  Future<void> _giveOnWeb(String link) async {
    final uri = Uri.tryParse(link);
    if (uri == null || !(uri.scheme == 'https' || uri.scheme == 'http')) return;
    final opened = await launchUrl(uri, mode: LaunchMode.externalApplication);
    if (!opened && mounted) toast(context, 'Could not open the payment page.');
  }

  Future<void> _sheet(bool pledge) async {
    final done = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (_) => _GiveSheet(
        slug: widget.slug,
        pledge: pledge,
        networks: Network.from(_data?['providers']),
        mobileOn: _data?['mobile_on'] != false,
        selcomOn: _data?['selcom_on'] == true,
      ),
    );
    if (done == true && mounted) await _load();
  }

  @override
  Widget build(BuildContext context) {
    final d = _data;
    final c = (d?['campaign'] as Map?)?.cast<String, dynamic>() ?? const {};
    final impact = (c['impact'] as Map?)?.cast<String, dynamic>();
    final tt = Theme.of(context).textTheme;
    return GlassScaffold(
      title: d == null ? 'Campaign' : '${c['title']}',
      actions: [
        if ('${c['share_url'] ?? ''}'.isNotEmpty)
          IconButton(
            tooltip: 'Copy link',
            onPressed: () {
              Clipboard.setData(ClipboardData(text: '${c['share_url']}'));
              toast(context, 'Link copied.');
            },
            icon: const Icon(Icons.link_rounded, color: Brand.maroon),
          ),
      ],
      body: d == null
          ? (_error != null
                ? EmptyState(icon: Icons.wifi_off_rounded, title: 'Could not open the campaign', text: _error, action: 'Try again', onAction: _load)
                : const Center(child: CircularProgressIndicator(strokeWidth: 2)))
          : RefreshIndicator(
              color: Brand.maroon,
              onRefresh: _load,
              child: ListView(
                padding: Layout.page(context, top: 12, bottom: MediaQuery.paddingOf(context).bottom + 28),
                children: [
                  CampaignTile(campaign: c, full: true),
                  if (impact != null) ...[
                    const SizedBox(height: 12),
                    Glass(
                      blur: false,
                      child: Row(
                        children: [
                          const Icon(Icons.auto_awesome_outlined, color: Brand.brass),
                          const SizedBox(width: 10),
                          Expanded(child: Text('${impact['value']} ${impact['label']}', style: tt.titleSmall)),
                        ],
                      ),
                    ),
                  ],
                  if ('${c['description'] ?? ''}'.isNotEmpty) ...[
                    const SizedBox(height: 12),
                    Glass(blur: false, child: RichBody(body: {'raw': '${c['description']}'})),
                  ],
                  const SizedBox(height: 14),
                  if (c['complete'] == true)
                    const Notice('This campaign has reached its goal. Thank you.', good: true, error: false)
                  else ...[
                    if ('${c['share_url'] ?? ''}'.isNotEmpty) ...[
                      BusyButton(label: 'Give now', icon: Icons.favorite_rounded, onPressed: () => _giveOnWeb('${c['share_url']}')),
                      const SizedBox(height: 8),
                    ],
                    OutlinedButton.icon(
                      onPressed: () => _sheet(true),
                      icon: const Icon(Icons.handshake_outlined, size: 18),
                      label: const Text('Pledge now, pay later'),
                    ),
                  ],
                ],
              ),
            ),
    );
  }
}

class _GiveSheet extends StatefulWidget {
  const _GiveSheet({required this.slug, required this.pledge, required this.networks, this.mobileOn = true, this.selcomOn = false});

  final String slug;
  final bool pledge;
  final List<Network> networks;
  final bool mobileOn;
  final bool selcomOn;

  @override
  State<_GiveSheet> createState() => _GiveSheetState();
}

class _GiveSheetState extends State<_GiveSheet> {
  final _amount = TextEditingController();
  final _phone = TextEditingController();
  String? _network;
  bool _paySelcom = false;
  String _channel = 'transfer';
  bool _anonymous = false;
  Map<String, String> _errors = const {};
  String? _notice;

  @override
  void dispose() {
    _amount.dispose();
    _phone.dispose();
    super.dispose();
  }

  bool get _useSelcom => widget.selcomOn && (_paySelcom || !widget.mobileOn);

  Future<void> _send() async {
    setState(() {
      _errors = const {};
      _notice = null;
    });
    final api = SessionScope.read(context).api;
    try {
      if (widget.pledge) {
        final data = await api.post(
          '/giving/${widget.slug}/pledge/',
          body: {'amount': _amount.text.trim(), 'phone': _phone.text.trim(), 'channel': _channel, 'anonymous': _anonymous},
        );
        if (!mounted) return;
        final navigator = Navigator.of(context);
        navigator.pop(true);
        await showHowToPay(navigator.context, Map<String, dynamic>.from(data['pledge'] as Map), data, message: '${data['message'] ?? ''}');
      } else {
        final data = await api.post(
          '/giving/${widget.slug}/give/',
          body: {
            'amount': _amount.text.trim(),
            'pay_by': _useSelcom ? 'selcom' : 'mobile',
            if (!_useSelcom) 'phone': _phone.text.trim(),
            if (!_useSelcom) 'provider': _network ?? '',
            'anonymous': _anonymous,
          },
        );
        if (!mounted) return;
        final payment = Map<String, dynamic>.from(data['payment'] as Map);
        final navigator = Navigator.of(context);
        final result = await waitForPayment(context, payment);
        if (!mounted) return;
        navigator.pop(result == 'paid');
      }
    } on ApiError catch (e) {
      if (mounted) {
        setState(() {
          _errors = e.fields;
          _notice = e.message;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Glass(
            tint: .92,
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(widget.pledge ? 'Pledge now, pay later' : 'Give now', style: Theme.of(context).textTheme.titleLarge),
                  const SizedBox(height: 12),
                  if (_notice != null) ...[Notice(_notice!), const SizedBox(height: 10)],
                  AppField(
                    controller: _amount,
                    label: 'Amount in TSh',
                    hint: 'At least 1,000',
                    keyboard: TextInputType.number,
                    formatters: [FilteringTextInputFormatter.digitsOnly],
                    error: _errors['amount'],
                    maxLength: 9,
                  ),
                  const SizedBox(height: 12),
                  if (widget.pledge) ...[
                    AppField(controller: _phone, label: 'Phone (optional)', keyboard: TextInputType.phone, error: _errors['phone'], maxLength: 20),
                    const SizedBox(height: 12),
                    DropdownButtonFormField<String>(
                      initialValue: _channel,
                      isExpanded: true,
                      decoration: InputDecoration(labelText: 'How you will pay', errorText: _errors['channel']),
                      items: const [
                        DropdownMenuItem(value: 'transfer', child: Text('Bank transfer or mobile money')),
                        DropdownMenuItem(value: 'office', child: Text('In person at the alumni office')),
                      ],
                      onChanged: (v) => setState(() => _channel = v ?? 'transfer'),
                    ),
                  ] else ...[
                    PayByChoice(selcom: _useSelcom, mobileOn: widget.mobileOn, selcomOn: widget.selcomOn, onChanged: (v) => setState(() => _paySelcom = v)),
                    if (!_useSelcom) ...[
                      const SizedBox(height: 12),
                      MobileMoneyFields(
                        phone: _phone,
                        networks: widget.networks,
                        network: _network,
                        onNetwork: (v) => setState(() => _network = v),
                        phoneError: _errors['phone'],
                      ),
                    ],
                  ],
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    value: _anonymous,
                    onChanged: (v) => setState(() => _anonymous = v),
                    title: const Text('Do not show my name'),
                  ),
                  const SizedBox(height: 6),
                  BusyButton(label: widget.pledge ? 'Make my pledge' : (_useSelcom ? 'Continue to pay' : 'Send payment request'), onPressed: _send),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// The pledge ID and the ways to pay: the office, bank accounts and
/// mobile money numbers set by the team.
Future<void> showHowToPay(BuildContext context, Map<String, dynamic> pledge, Map<String, dynamic> details, {String message = ''}) {
  final office = (details['office'] as Map?)?.cast<String, dynamic>() ?? const {};
  final banks = [for (final b in (details['banks'] as List?) ?? const []) Map<String, dynamic>.from(b as Map)];
  final mobile = List<String>.from((details['mobile_money'] as List?) ?? const []);
  return showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    backgroundColor: Colors.transparent,
    builder: (context) {
      final tt = Theme.of(context).textTheme;
      Widget line(String text) => Padding(
        padding: const EdgeInsets.only(top: 2),
        child: SelectableText(text, style: tt.bodyMedium),
      );
      return SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Glass(
            tint: .94,
            child: ConstrainedBox(
              constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * .8),
              child: SingleChildScrollView(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (message.isNotEmpty) ...[Notice(message, good: true, error: false), const SizedBox(height: 12)],
                    Text('Pledge ${pledge['reference']}', style: tt.titleLarge),
                    Text('${tsh(pledge['amount'])} for ${pledge['campaign']}', style: tt.bodySmall),
                    const SizedBox(height: 6),
                    Text('Use your pledge ID as the reference when you pay.', style: tt.bodySmall),
                    if (pledge['channel'] == 'office' && '${office['address'] ?? ''}'.isNotEmpty) ...[
                      const SizedBox(height: 14),
                      Text('At the alumni office', style: tt.titleSmall),
                      line('${office['address']}'),
                      if ('${office['hours'] ?? ''}'.isNotEmpty) line('${office['hours']}'),
                      if ('${office['phone'] ?? ''}'.isNotEmpty) line('${office['phone']}'),
                    ],
                    if (banks.isNotEmpty) ...[
                      const SizedBox(height: 14),
                      Text(banks.length == 1 ? 'Bank account' : 'Bank accounts', style: tt.titleSmall),
                      for (final b in banks)
                        Padding(
                          padding: const EdgeInsets.only(top: 6),
                          child: Container(
                            width: double.infinity,
                            padding: const EdgeInsets.all(10),
                            decoration: BoxDecoration(color: Brand.cream, borderRadius: BorderRadius.circular(12)),
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text('${b['name']} (${b['currency']})', style: const TextStyle(fontWeight: FontWeight.w600)),
                                line('${b['account_name']}'),
                                line('${b['account_number']}'),
                                if ('${b['branch'] ?? ''}'.isNotEmpty) line('Branch: ${b['branch']}'),
                                if ('${b['swift'] ?? ''}'.isNotEmpty) line('SWIFT: ${b['swift']}'),
                              ],
                            ),
                          ),
                        ),
                    ],
                    if (mobile.isNotEmpty) ...[const SizedBox(height: 14), Text('Mobile money', style: tt.titleSmall), for (final m in mobile) line(m)],
                    const SizedBox(height: 16),
                    SizedBox(
                      width: double.infinity,
                      child: FilledButton(onPressed: () => Navigator.pop(context), child: const Text('Done')),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      );
    },
  );
}
