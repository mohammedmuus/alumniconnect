import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/api.dart';
import '../../core/forms.dart';
import '../../core/glass.dart';
import '../../core/layout.dart';
import '../../core/session.dart';
import '../../core/theme.dart';
import '../../core/widgets.dart';

class _Question {
  _Question({this.kind = 'choice', String text = '', List<String>? choices, this.answer, String points = '1'})
      : text = TextEditingController(text: text),
        points = TextEditingController(text: points),
        choices = [for (final c in choices ?? const ['', '']) TextEditingController(text: c)];

  String kind;
  int? answer;
  final TextEditingController text;
  final TextEditingController points;
  final List<TextEditingController> choices;

  void dispose() {
    text.dispose();
    points.dispose();
    for (final c in choices) {
      c.dispose();
    }
  }

  Map<String, dynamic> toJson() => {
        'kind': kind,
        'text': text.text.trim(),
        'points': int.tryParse(points.text.trim()) ?? 1,
        if (kind == 'choice') 'choices': [for (final c in choices) c.text.trim()],
        if (kind == 'choice') 'answer': answer,
      };
}

/// A test for applicants: timed, with choice questions marked at once and
/// short written answers you mark yourself.
class TestForm extends StatefulWidget {
  const TestForm({super.key, required this.jobId, this.test});

  final int jobId;
  final Map<String, dynamic>? test;

  @override
  State<TestForm> createState() => _TestFormState();
}

class _TestFormState extends State<TestForm> {
  final _title = TextEditingController();
  final _instructions = TextEditingController();
  final _minutes = TextEditingController(text: '30');
  DateTime? _closes;
  final List<_Question> _questions = [];
  Map<String, String> _errors = const {};
  String? _notice;

  @override
  void initState() {
    super.initState();
    final t = widget.test;
    if (t != null) {
      _title.text = '${t['title'] ?? ''}';
      _instructions.text = '${t['instructions'] ?? ''}';
      _minutes.text = '${t['minutes'] ?? 30}';
      _closes = DateTime.tryParse('${t['closes_at'] ?? ''}')?.toLocal();
      for (final q in (t['questions'] as List?) ?? const []) {
        final m = Map<String, dynamic>.from(q as Map);
        _questions.add(_Question(
          kind: '${m['kind']}',
          text: '${m['text'] ?? ''}',
          choices: [for (final c in (m['choices'] as List?) ?? const []) '$c'],
          answer: m['answer'] is int ? m['answer'] as int : null,
          points: '${m['points'] ?? 1}',
        ));
      }
    }
    if (_questions.isEmpty) _questions.add(_Question());
  }

  @override
  void dispose() {
    _title.dispose();
    _instructions.dispose();
    _minutes.dispose();
    for (final q in _questions) {
      q.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    setState(() {
      _errors = const {};
      _notice = null;
    });
    for (final q in _questions) {
      if (q.kind == 'choice' && q.text.text.trim().isNotEmpty && q.answer == null) {
        setState(() => _notice = 'Mark the right answer for each choice question.');
        return;
      }
    }
    final body = {
      'title': _title.text.trim(),
      'instructions': _instructions.text.trim(),
      'minutes': _minutes.text.trim(),
      'closes_at': _closes == null ? '' : isoMinute(_closes!),
      'questions': [for (final q in _questions) q.toJson()],
    };
    final path = widget.test == null ? '/hiring/jobs/${widget.jobId}/tests/' : '/hiring/jobs/${widget.jobId}/tests/${widget.test!['id']}/';
    try {
      final data = await SessionScope.read(context).api.post(path, body: body);
      if (!mounted) return;
      toast(context, '${data['message'] ?? 'Saved.'}');
      Navigator.of(context).pop(true);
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
    const gap = SizedBox(height: 12);
    final tt = Theme.of(context).textTheme;
    return GlassScaffold(
      title: widget.test == null ? 'New test' : 'Edit test',
      body: ListView(
        padding: Layout.page(context, top: 12, max: 620, bottom: MediaQuery.paddingOf(context).bottom + 28),
        keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
        children: [
          Glass(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (_notice != null) ...[Notice(_notice!), gap],
                AppField(controller: _title, label: 'Title', error: _errors['title'], maxLength: 150, capitalization: TextCapitalization.sentences),
                gap,
                AreaField(controller: _instructions, label: 'Instructions (optional)', error: _errors['instructions'], lines: 3, maxLength: 2000),
                gap,
                AppField(
                  controller: _minutes,
                  label: 'Minutes allowed',
                  keyboard: TextInputType.number,
                  formatters: [FilteringTextInputFormatter.digitsOnly],
                  error: _errors['minutes'],
                  maxLength: 3,
                ),
                gap,
                DateTimeField(label: 'Last day to take it (optional)', value: _closes, optional: true, error: _errors['closes_at'], onChanged: (v) => setState(() => _closes = v)),
              ],
            ),
          ),
          if (_errors['questions_json'] != null) Padding(padding: const EdgeInsets.only(top: 8), child: Notice(_errors['questions_json']!)),
          const SizedBox(height: 14),
          for (var i = 0; i < _questions.length; i++) ...[
            Glass(
              blur: false,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(children: [
                    Expanded(child: Text('Question ${i + 1}', style: tt.titleSmall)),
                    if (_questions.length > 1)
                      IconButton(
                        tooltip: 'Remove',
                        onPressed: () => setState(() => _questions.removeAt(i).dispose()),
                        icon: const Icon(Icons.close_rounded, color: Brand.muted),
                      ),
                  ]),
                  Segments(
                    value: _questions[i].kind,
                    onChanged: (v) => setState(() => _questions[i].kind = v),
                    items: const [('choice', 'Choose an answer', 0), ('short', 'Written answer', 0)],
                  ),
                  gap,
                  TextField(
                    controller: _questions[i].text,
                    minLines: 2,
                    maxLines: 6,
                    maxLength: 1000,
                    textCapitalization: TextCapitalization.sentences,
                    decoration: const InputDecoration(labelText: 'Question', alignLabelWithHint: true),
                  ),
                  if (_questions[i].kind == 'choice') ...[
                    RadioGroup<int>(
                      groupValue: _questions[i].answer,
                      onChanged: (v) => setState(() => _questions[i].answer = v),
                      child: Column(children: [
                    for (var c = 0; c < _questions[i].choices.length; c++)
                      Padding(
                        padding: const EdgeInsets.only(bottom: 8),
                        child: Row(children: [
                          Radio<int>(value: c),
                          Expanded(
                            child: TextField(
                              controller: _questions[i].choices[c],
                              maxLength: 300,
                              decoration: InputDecoration(labelText: 'Choice ${c + 1}', counterText: '', isDense: true),
                            ),
                          ),
                          if (_questions[i].choices.length > 2)
                            IconButton(
                              tooltip: 'Remove choice',
                              onPressed: () => setState(() {
                                _questions[i].choices.removeAt(c).dispose();
                                final a = _questions[i].answer;
                                if (a != null && a >= c) _questions[i].answer = a == c ? null : a - 1;
                              }),
                              icon: const Icon(Icons.remove_circle_outline_rounded, size: 20, color: Brand.muted),
                            ),
                        ]),
                      ),
                      ]),
                    ),
                    if (_questions[i].choices.length < 6)
                      Align(
                        alignment: Alignment.centerLeft,
                        child: TextButton.icon(
                          onPressed: () => setState(() => _questions[i].choices.add(TextEditingController())),
                          icon: const Icon(Icons.add_rounded, size: 18),
                          label: const Text('Add a choice'),
                        ),
                      ),
                    Text('Tap the circle beside the right answer.', style: tt.bodySmall),
                  ],
                  gap,
                  SizedBox(
                    width: 120,
                    child: TextField(
                      controller: _questions[i].points,
                      keyboardType: TextInputType.number,
                      inputFormatters: [FilteringTextInputFormatter.digitsOnly, LengthLimitingTextInputFormatter(2)],
                      decoration: const InputDecoration(labelText: 'Points', isDense: true),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 10),
          ],
          TextButton.icon(onPressed: () => setState(() => _questions.add(_Question())), icon: const Icon(Icons.add_rounded, size: 18), label: const Text('Add a question')),
          const SizedBox(height: 14),
          BusyButton(label: 'Save test', onPressed: _save),
        ],
      ),
    );
  }
}
