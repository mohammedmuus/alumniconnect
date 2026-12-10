import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

/// Shared bits for the app's forms: a date and time picker field and a
/// dropdown, both sized like the other inputs.

String isoMinute(DateTime d) =>
    '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}'
    'T${d.hour.toString().padLeft(2, '0')}:${d.minute.toString().padLeft(2, '0')}';

String isoDay(DateTime d) => '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';

String hhmm(TimeOfDay t) => '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';

String readableDay(DateTime d) {
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  return '${d.day} ${months[d.month - 1]} ${d.year}';
}

String readableTime(TimeOfDay t) {
  final hour = t.hourOfPeriod == 0 ? 12 : t.hourOfPeriod;
  return '$hour:${t.minute.toString().padLeft(2, '0')} ${t.period == DayPeriod.am ? 'AM' : 'PM'}';
}

/// A field that opens the date picker, and the time picker when [withTime].
class DateTimeField extends StatelessWidget {
  const DateTimeField({super.key, required this.label, required this.value, required this.onChanged, this.withTime = true, this.error, this.optional = false});

  final String label;
  final DateTime? value;
  final ValueChanged<DateTime?> onChanged;
  final bool withTime;
  final String? error;
  final bool optional;

  Future<void> _pick(BuildContext context) async {
    final now = DateTime.now();
    final start = value ?? now.add(const Duration(days: 7));
    final day = await showDatePicker(context: context, initialDate: start, firstDate: DateTime(now.year - 1), lastDate: DateTime(now.year + 5));
    if (day == null || !context.mounted) return;
    if (!withTime) {
      onChanged(DateTime(day.year, day.month, day.day));
      return;
    }
    final time = await showTimePicker(context: context, initialTime: TimeOfDay.fromDateTime(start));
    if (time == null) return;
    onChanged(DateTime(day.year, day.month, day.day, time.hour, time.minute));
  }

  @override
  Widget build(BuildContext context) {
    final v = value;
    final text = v == null
        ? ''
        : withTime
        ? '${readableDay(v)}, ${readableTime(TimeOfDay.fromDateTime(v))}'
        : readableDay(v);
    return InkWell(
      borderRadius: BorderRadius.circular(12),
      onTap: () => _pick(context),
      child: InputDecorator(
        decoration: InputDecoration(
          labelText: label,
          errorText: error,
          suffixIcon: optional && v != null
              ? IconButton(tooltip: 'Clear', icon: const Icon(Icons.close_rounded, size: 18), onPressed: () => onChanged(null))
              : const Icon(Icons.calendar_month_outlined, size: 20),
        ),
        isEmpty: v == null,
        child: Text(text, maxLines: 1, overflow: TextOverflow.ellipsis),
      ),
    );
  }
}

/// A dropdown from value and label pairs.
class PickField extends StatelessWidget {
  const PickField({super.key, required this.label, required this.value, required this.options, required this.onChanged, this.error, this.emptyLabel});

  final String label;
  final String? value;
  final List<(String, String)> options;
  final ValueChanged<String?> onChanged;
  final String? error;
  final String? emptyLabel;

  @override
  Widget build(BuildContext context) {
    final known = options.any((o) => o.$1 == value);
    return DropdownButtonFormField<String>(
      initialValue: known ? value : (emptyLabel != null ? '' : null),
      isExpanded: true,
      decoration: InputDecoration(labelText: label, errorText: error),
      items: [
        if (emptyLabel != null) DropdownMenuItem(value: '', child: Text(emptyLabel!)),
        for (final (v, l) in options)
          DropdownMenuItem(
            value: v,
            child: Text(l, maxLines: 1, overflow: TextOverflow.ellipsis),
          ),
      ],
      onChanged: onChanged,
    );
  }
}

/// A multi line text box with a label and an error.
class AreaField extends StatelessWidget {
  const AreaField({super.key, required this.controller, required this.label, this.error, this.hint, this.maxLength = 4000, this.lines = 4});

  final TextEditingController controller;
  final String label;
  final String? error;
  final String? hint;
  final int maxLength;
  final int lines;

  @override
  Widget build(BuildContext context) {
    return TextField(
      controller: controller,
      minLines: lines,
      maxLines: lines + 6,
      maxLength: maxLength,
      textCapitalization: TextCapitalization.sentences,
      decoration: InputDecoration(labelText: label, hintText: hint, errorText: error, alignLabelWithHint: true),
    );
  }
}

/// Fills a code box from the clipboard, for codes copied from the email.
/// Only a 6 digit number is taken; anything else leaves the box as it was.
class PasteCodeButton extends StatelessWidget {
  const PasteCodeButton({super.key, required this.controller, this.onPasted});

  final TextEditingController controller;
  final VoidCallback? onPasted;

  Future<void> _paste(BuildContext context) async {
    final data = await Clipboard.getData(Clipboard.kTextPlain);
    final match = RegExp(r'(?<!\d)\d{6}(?!\d)').firstMatch(data?.text ?? '');
    if (!context.mounted) return;
    if (match == null) {
      ScaffoldMessenger.maybeOf(context)?.showSnackBar(const SnackBar(content: Text('Copy the 6 digit code from the email first.')));
      return;
    }
    controller.text = match.group(0)!;
    controller.selection = TextSelection.collapsed(offset: controller.text.length);
    onPasted?.call();
  }

  @override
  Widget build(BuildContext context) {
    return Align(
      alignment: Alignment.centerRight,
      child: TextButton.icon(onPressed: () => _paste(context), icon: const Icon(Icons.content_paste_rounded, size: 18), label: const Text('Paste code')),
    );
  }
}
